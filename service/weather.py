"""Read-only, independently cached Home Assistant weather sections."""
from service.settings import display_feature_enabled
import copy
import math
import threading
import time
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
import requests

STOCKHOLM = ZoneInfo('Europe/Stockholm')
STALE_SECONDS = 35 * 60


def number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None


def timestamp(value):
    try:
        stamp = datetime.fromisoformat(value)
        return stamp.isoformat() if stamp.tzinfo else None
    except (ValueError, TypeError):
        return None


def wind_ms(value, unit):
    value = number(value)
    factor = {'m/s': 1, 'km/h': 1/3.6, 'kph': 1/3.6, 'mph': .44704, 'kn': .514444, 'knots': .514444}.get(unit)
    return round(value * factor, 2) if value is not None and factor else None


def celsius(value, unit):
    value = number(value)
    return (value-32)*5/9 if value is not None and unit in ('°F', 'F') else value


def forecast_rows(rows, attrs):
    result = []
    for item in rows[:72]:
        if not isinstance(item, dict) or not timestamp(item.get('datetime')):
            continue
        row = {'datetime': timestamp(item['datetime']), 'condition': str(item.get('condition', 'unknown'))[:60]}
        for key in ('temperature', 'templow'):
            row[key] = celsius(item.get(key), attrs.get('temperature_unit'))
        for key in ('precipitation', 'precipitation_probability', 'wind_bearing', 'uv_index'):
            row[key] = number(item.get(key))
        if row['precipitation'] is not None and attrs.get('precipitation_unit') in ('in', 'inches'):
            row['precipitation'] *= 25.4
        if row['precipitation_probability'] is not None and not 0 <= row['precipitation_probability'] <= 100:
            row['precipitation_probability'] = None
        for key in ('wind_speed', 'wind_gust_speed'):
            row[key] = wind_ms(item.get(key), attrs.get('wind_speed_unit'))
        result.append(row)
    return sorted(result, key=lambda row: datetime.fromisoformat(row['datetime']))


def normalize(state, forecast):
    if not isinstance(state, dict) or not isinstance(state.get('attributes'), dict):
        raise ValueError('Invalid weather state')
    attrs = state['attributes']
    result = {'condition': str(state.get('state', 'unknown'))[:60], 'temperature_unit': '°C',
              'wind_speed_unit': 'm/s', 'precipitation_unit': 'mm',
              'attribution': str(attrs.get('attribution', ''))[:250], 'friendly_name': str(attrs.get('friendly_name', 'Home'))[:60],
              'source_updated_at': timestamp(state.get('last_reported') or state.get('last_updated')),
              'forecast': forecast_rows(forecast, attrs), 'timezone': attrs.get('time_zone') or attrs.get('timezone')}
    for key in ('temperature', 'apparent_temperature', 'dew_point'):
        result[key] = celsius(attrs.get(key), attrs.get('temperature_unit'))
    for key in ('humidity', 'wind_bearing', 'uv_index', 'pressure'):
        result[key] = number(attrs.get(key))
    for key in ('wind_speed', 'wind_gust_speed'):
        result[key] = wind_ms(attrs.get(key), attrs.get('wind_speed_unit'))
    return result


def snow_days(hourly, zone_name):
    """Estimate fresh snow once in the backend, only for complete hourly local days.

    HA hourly timestamps start precipitation periods. An adjacent one-hour
    timestamp is required, including at the next midnight, to reject coarse
    or incomplete forecasts. Use UTC durations so DST days have 23/25 hours.
    """
    zone = ZoneInfo(zone_name)
    rows = []
    for item in hourly:
        stamp = timestamp(item.get('datetime'))
        if stamp:
            rows.append((datetime.fromisoformat(stamp).astimezone(timezone.utc), item))
    rows.sort(key=lambda pair: pair[0])
    result = {}
    for date in {stamp.astimezone(zone).date() for stamp, _ in rows}:
        start = datetime.combine(date, datetime.min.time(), zone).astimezone(timezone.utc)
        end = datetime.combine(date + timedelta(days=1), datetime.min.time(), zone).astimezone(timezone.utc)
        selected = [(i, stamp, item) for i, (stamp, item) in enumerate(rows) if start <= stamp < end]
        complete = len(selected) == int((end-start).total_seconds()/3600)
        snow = 0.0
        mixed = False
        for offset, (i, stamp, item) in enumerate(selected):
            amount = number(item.get('precipitation'))
            condition = item.get('condition')
            valid = amount is not None and amount >= 0
            complete = complete and stamp == start + timedelta(hours=offset)
            complete = complete and i+1 < len(rows) and rows[i+1][0]-stamp == timedelta(hours=1)
            complete = complete and valid and (amount == 0 or condition in (
                'rainy', 'pouring', 'lightning-rainy', 'snowy', 'snowy-rainy', 'hail'))
            if valid and amount > 0:
                if condition == 'snowy':
                    snow += amount  # Estimated 10:1 snow/water ratio: 1 mm -> 1 cm.
                else:
                    mixed = True
        result[date.isoformat()] = {'complete': bool(complete), 'snow_expected': snow > 0,
                                   'snow_cm': round(snow, 4) if complete else None, 'mixed': mixed}
    return result


class WeatherState:
    def __init__(self, clock=time.time):
        self.clock, self.lock, self.items = clock, threading.RLock(), {}
        self.sun = {}

    def put(self, entity, value):
        # Compatibility for fixtures and callers with a complete daily snapshot.
        self.update_section(entity, 'current', {k:v for k,v in value.items() if k != 'forecast'})
        self.update_section(entity, 'daily', value.get('forecast', []))

    def update_section(self, entity, section, value):
        with self.lock:
            item = self.items.setdefault(entity, {'sections': {}, 'failures': {}})
            if section == 'current':
                item.update(copy.deepcopy(value))
            else:
                item[section] = copy.deepcopy(value)
            item['sections'][section] = self.clock()
            item['failures'][section] = False
            if section == 'current':
                item['last_success'] = self.clock()

    def failed(self, entity, section):
        with self.lock:
            self.items.setdefault(entity, {'sections': {}, 'failures': {}})['failures'][section] = True

    def put_sun(self, value):
        with self.lock:
            self.sun = copy.deepcopy(value)

    def snapshot(self, entity):
        with self.lock:
            value = copy.deepcopy(self.items.get(entity, {}))
            value['sun'] = copy.deepcopy(self.sun)
        sections = value.get('sections', {})
        value['connecting'] = 'current' not in sections
        value['section_stale'] = {key: key not in sections or self.clock()-sections[key] > STALE_SECONDS
                                  for key in ('current', 'hourly', 'daily')}
        value['stale'] = value['section_stale']['current'] or any(self.clock()-t > STALE_SECONDS for t in sections.values())
        value['forecast'] = value.get('daily', [])
        value['forecast_failed'] = bool(value.get('failures', {}).get('daily'))
        return value


class WeatherWorker:
    INTERVAL = 1800
    RETRY = 300

    def __init__(self, store, state, session=None, clock=time.monotonic):
        self.store, self.state = store, state
        self.session = session or requests.Session()
        self.clock, self.due, self.attributes = clock, {}, {}
        self.connection = None
        self.stop = threading.Event()
        self.thread = None

    def poll(self):
        settings = self.store.snapshot()
        ha = settings['connections']['home_assistant']
        entities = {d['idle_weather_entity'] for d in settings['displays'] if display_feature_enabled(d, 'weather')}
        connection = (ha['url'], ha['token'])
        if connection != self.connection:
            self.due.clear(); self.connection = connection
        headers = {'Authorization': 'Bearer ' + ha['token']}
        base = ha['url'].rstrip('/')
        for entity in sorted(entities):
            for section in ('current', 'hourly', 'daily'):
                if self.stop.is_set():
                    return
                if not any(display_feature_enabled(d, 'weather') and d.get('idle_weather_entity') == entity
                           for d in self.store.snapshot()['displays']):
                    break
                key = (entity, section)
                if self.clock() < self.due.get(key, float('-inf')):
                    continue
                try:
                    if section == 'current':
                        response = self.session.get(base+'/api/states/'+entity, headers=headers, timeout=(3, 5), allow_redirects=False)
                        response.raise_for_status(); raw = response.json()
                        if raw.get('state') in ('unknown','unavailable'): raise ValueError('Weather unavailable')
                        value = normalize(raw, [])
                        value.pop('forecast')
                        self.attributes[entity] = raw['attributes']
                    else:
                        response = self.session.post(base+'/api/services/weather/get_forecasts?return_response', headers=headers,
                            json={'entity_id': entity, 'type': section}, timeout=(3, 5), allow_redirects=False)
                        response.raise_for_status(); rows = response.json()['service_response'][entity]['forecast']
                        if not isinstance(rows, list) or not rows:
                            raise ValueError('Invalid forecast')
                        value = forecast_rows(rows, self.attributes.get(entity, {}))
                    self.state.update_section(entity, section, value)
                    self.due[key] = self.clock()+self.INTERVAL
                except (requests.RequestException, ValueError, KeyError, TypeError):
                    self.state.failed(entity, section)
                    self.due[key] = self.clock()+self.RETRY
        entities = {d['idle_weather_entity'] for d in self.store.snapshot()['displays'] if display_feature_enabled(d, 'weather')}
        if entities and not self.stop.is_set() and self.clock() >= self.due.get(('sun', 'current'), float('-inf')):
            try:
                response = self.session.get(base+'/api/states/sun.sun', headers=headers, timeout=(3, 5), allow_redirects=False)
                response.raise_for_status(); raw=response.json(); attrs=raw['attributes']
                if raw.get('state') not in ('above_horizon','below_horizon') or not isinstance(attrs,dict): raise ValueError('Sun unavailable')
                self.state.put_sun({'above_horizon': raw.get('state') == 'above_horizon', 'observed_at': time.time(),
                    'next_rising': timestamp(attrs.get('next_rising')), 'next_setting': timestamp(attrs.get('next_setting'))})
                self.due[('sun', 'current')] = self.clock()+self.INTERVAL
            except (requests.RequestException, ValueError, KeyError, TypeError):
                self.due[('sun', 'current')] = self.clock()+self.RETRY

    def start(self):
        def run():
            while not self.stop.is_set():
                self.poll()
                self.stop.wait(1)
        self.thread = threading.Thread(target=run, name='weather', daemon=True)
        self.thread.start()

    def close(self):
        self.stop.set()
        if self.thread:
            self.thread.join(timeout=18)
        self.session.close()
