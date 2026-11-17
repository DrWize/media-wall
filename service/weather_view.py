"""Weather presentation from cached data; no network access."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import math
from service.weather import STOCKHOLM, timestamp

CONDITIONS = {
 'sunny': ('Soligt','Sunny','day'), 'clear-night': ('Klart','Clear','night'),
 'partlycloudy': ('Växlande molnighet','Partly cloudy','cloudy-day-3'), 'cloudy': ('Molnigt','Cloudy','cloudy'),
 'rainy': ('Regn','Rain','rainy-4'), 'pouring': ('Kraftigt regn','Heavy rain','rainy-6'),
 'lightning': ('Åska','Thunderstorm','thunder'), 'lightning-rainy': ('Åska och regn','Thunderstorm with rain','storm-rain'),
 'snowy': ('Snö','Snow','snowy-6'), 'snowy-rainy': ('Snöblandat regn','Sleet','sleet'),
 'fog': ('Dimma','Fog','fog'), 'hail': ('Hagel','Hail','hail'),
 'windy': ('Blåsigt','Windy','wind'), 'windy-variant': ('Blåsigt och molnigt','Windy and cloudy','wind-cloud'),
 'exceptional': ('Ovanligt väder','Exceptional weather','unknown'), 'unknown': ('Ej tillgängligt','Unavailable','unknown'),
 'unavailable': ('Ej tillgängligt','Unavailable','unknown')}
PALETTE = {'sun':'#16668c','cloud':'#435366','rain':'#19364e','snow':'#356581','night':'#12253e'}
WORDS = {
 'sv': dict(hourly='Kommande timmar',daily='5-dygnsprognos',today='Idag',feels='Känns som',wind='Vind / byar',humidity='Luftfuktighet',uv='UV-index',rain_today='Regn idag',rain_tomorrow='Regn imorgon',updated='Uppdaterad',stale='Visar äldre väderdata',connecting='Ansluter till Home Assistant',partial='Delar av prognosen saknas',credits='Väder: Met.no via Home Assistant · Ikoner: amCharts (CC BY 4.0)'),
 'en': dict(hourly='Next hours',daily='5-day forecast',today='Today',feels='Feels like',wind='Wind / gusts',humidity='Humidity',uv='UV index',rain_today='Rain today',rain_tomorrow='Rain tomorrow',updated='Updated',stale='Showing older weather data',connecting='Connecting to Home Assistant',partial='Some forecast sections unavailable',credits='Weather: Met.no via Home Assistant · Icons: amCharts (CC BY 4.0)')}
DAYS = {'sv':['mån','tis','ons','tor','fre','lör','sön'],'en':['Mon','Tue','Wed','Thu','Fri','Sat','Sun']}

def fmt(value, suffix='', digits=0):
    if value is None: return '—'
    value=math.copysign(math.floor(abs(value)*10**digits+.5)/10**digits,value)
    return f'{value:.{digits}f}{suffix}'

def local_time(now, format='24h'):
    return now.strftime('%H:%M') if format == '24h' else f"{now.hour%12 or 12}:{now.minute:02d} {'AM' if now.hour<12 else 'PM'}"

def daylight(sun, now):
    transitions=[]
    for key, value in (('next_rising',True),('next_setting',False)):
        stamp=timestamp(sun.get(key))
        if stamp: transitions.append((datetime.fromisoformat(stamp),value))
    state=sun.get('above_horizon', 6 <= now.hour < 18)
    for stamp, value in sorted(transitions):
        if stamp <= now: state=value
    return state

def icon(condition, day=True):
    name=CONDITIONS.get(condition,CONDITIONS['unknown'])[2]
    if condition=='partlycloudy' and not day: name='cloudy-night-3'
    if condition=='sunny' and not day: name='night'
    if condition=='clear-night' and day: name='day'
    return name

def present(snapshot, settings=None, location='', now=None):
    settings=settings or {}; lang=settings.get('language','sv'); clock=settings.get('clock_format','24h')
    forecast_zone=ZoneInfo(settings.get('forecast_timezone') or snapshot.get('timezone') or 'Europe/Stockholm')
    clock_zone=ZoneInfo(settings.get('clock_timezone') or 'Europe/Stockholm')
    now=(now or datetime.now(STOCKHOLM)).astimezone(forecast_zone)
    clock_now=now.astimezone(clock_zone)
    sun=snapshot.get('sun',{}) if forecast_zone == clock_zone else {}
    words=WORDS[lang]; day=daylight(sun,now); condition=snapshot.get('condition','unknown')
    if condition=='sunny' and not day: condition='clear-night'
    elif condition=='clear-night' and day: condition='sunny'
    theme='night' if not day else 'rain' if condition in ('rainy','pouring','lightning','lightning-rainy') else 'snow' if condition in ('snowy','snowy-rainy','hail') else 'sun' if condition=='sunny' else 'cloud'
    def row(item, daily=False):
        stamp=datetime.fromisoformat(item['datetime']).astimezone(forecast_zone)
        return {**item,'label': words['today'] if daily and stamp.date()==now.date() else DAYS[lang][stamp.weekday()] if daily else local_time(stamp,clock),
                'icon':icon(item['condition'], daylight(sun,stamp) if not daily else True)}
    hourly=[row(item) for item in snapshot.get('hourly',[]) if datetime.fromisoformat(item['datetime'])>now][:6]
    daily=[row(item,True) for item in snapshot.get('daily',snapshot.get('forecast',[])) if datetime.fromisoformat(item['datetime']).astimezone(forecast_zone).date()>=now.date()][:5]
    def on_date(date):
        return next((item for item in daily if datetime.fromisoformat(item['datetime']).astimezone(forecast_zone).date()==date),{})
    today=on_date(now.date())
    tomorrow=on_date(now.date()+timedelta(days=1))
    status=words['connecting'] if snapshot.get('connecting') else words['stale'] if snapshot.get('stale') else words['partial'] if any(snapshot.get('failures',{}).values()) else ''
    updated=snapshot.get('source_updated_at')
    return dict(location=location or snapshot.get('friendly_name') or 'Home', clock=local_time(clock_now,clock), date=f"{DAYS[lang][clock_now.weekday()]} {clock_now:%d.%m}",
                condition=CONDITIONS.get(condition,CONDITIONS['unknown'])[0 if lang=='sv' else 1],icon=icon(condition,day),theme=theme,color=PALETTE[theme],
                hourly=hourly,daily=daily,today=today,tomorrow=tomorrow,words=words,status=status,
                updated=local_time(datetime.fromisoformat(updated).astimezone(forecast_zone),clock) if updated else '—')
