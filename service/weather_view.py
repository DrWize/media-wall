"""Weather presentation from cached data; no network access."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import math
from service.weather import STOCKHOLM, timestamp, snow_days, number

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
DETAIL_WORDS = {
    'en': dict(unavailable='Unavailable', dry='No precipitation expected', snow_missing='Snow estimate unavailable',
               snow='Estimated snow', today='today', tomorrow='tomorrow', total='Total', uv='UV'),
    'sv': dict(unavailable='Ej tillgängligt', dry='Ingen nederbörd väntas', snow_missing='Snöprognos saknas',
               snow='Uppskattad nysnö', today='idag', tomorrow='imorgon', total='Totalt', uv='UV')}


def precipitation_detail(row, snow, lang, tomorrow=False):
    words = DETAIL_WORDS[lang]
    when = words['tomorrow' if tomorrow else 'today']
    amount = number(row.get('precipitation'))
    amount = amount if amount is not None and amount >= 0 else None
    condition = row.get('condition')
    title = precipitation_label(condition, lang, tomorrow)
    result = dict(title=title, value=words['unavailable'], icon=None, note='', numeric=False)
    if amount == 0 and not snow.get('snow_expected'):
        result.update(title=precipitation_label(None, lang, tomorrow), value=words['dry'])
    elif condition == 'snowy' or snow.get('snow_expected'):
        cm = number(snow.get('snow_cm')) if snow.get('complete') else None
        result.update(title=words['snow']+' '+when, value=words['snow_missing'])
        if cm is not None and cm > 0:
            result.update(value='≈'+fmt(cm,' cm',1), icon='snowy-6', numeric=True)
            if snow.get('mixed') and amount is not None:
                result['note'] = words['total']+': '+fmt(amount,' mm',1)
    elif amount is not None:
        result.update(value=fmt(amount,' mm',1), numeric=True)
        if condition in ('rainy','pouring','lightning-rainy','snowy-rainy','hail'):
            result['icon'] = icon(condition)
    return result


def detail_cards(snapshot, today, tomorrow, snow_by_date, dates, lang):
    w = WORDS[lang]; d = DETAIL_WORDS[lang]
    cards = [dict(title=w['wind'], value=fmt(snapshot.get('wind_speed'),'',1)+' / '+fmt(snapshot.get('wind_gust_speed'),' m/s',1), icon=None, note='', numeric=True),
             dict(title=w['humidity'], value=fmt(snapshot.get('humidity'),'%'), icon=None, note='', numeric=True)]
    uv = [number(row.get('uv_index')) for row in (today,tomorrow)]
    uv = [v if v is not None and v >= 0 else None for v in uv]
    # Hide only when both forecasts are known and below the threshold.
    if not all(v is not None and v < 3 for v in uv):
        for i, value in enumerate(uv):
            cards.append(dict(title='UV '+d['tomorrow' if i else 'today'], value=fmt(value,'',1) if value is not None else d['unavailable'],
                              icon='day' if value is not None else None, note='', numeric=value is not None))
    for i, row in enumerate((today,tomorrow)):
        cards.append(precipitation_detail(row, snow_by_date.get(dates[i],{}), lang, bool(i)))
    return cards


DAYS = {'sv':['mån','tis','ons','tor','fre','lör','sön'],'en':['Mon','Tue','Wed','Thu','Fri','Sat','Sun']}

def precipitation_label(condition, language, tomorrow=False):
    """Name the daily condition without interpreting the precipitation amount."""
    kind = {'rainy': 'rain', 'pouring': 'rain', 'lightning-rainy': 'rain',
            'snowy': 'snow', 'snowy-rainy': 'sleet', 'hail': 'hail'}.get(condition, 'precipitation')
    names = {'sv': {'rain': 'Regn', 'snow': 'Snö', 'sleet': 'Snöblandat', 'hail': 'Hagel', 'precipitation': 'Nederbörd'},
             'en': {'rain': 'Rain', 'snow': 'Snow', 'sleet': 'Sleet', 'hail': 'Hail', 'precipitation': 'Precipitation'}}
    when = ('imorgon' if tomorrow else 'idag') if language == 'sv' else ('tomorrow' if tomorrow else 'today')
    return f'{names[language][kind]} {when}'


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
    words=dict(WORDS[lang]); day=daylight(sun,now); condition=snapshot.get('condition','unknown')
    if condition=='sunny' and not day: condition='clear-night'
    elif condition=='clear-night' and day: condition='sunny'
    theme='night' if not day else 'rain' if condition in ('rainy','pouring','lightning','lightning-rainy') else 'snow' if condition in ('snowy','snowy-rainy','hail') else 'sun' if condition=='sunny' else 'cloud'
    def row(item, daily=False):
        stamp=datetime.fromisoformat(item['datetime']).astimezone(forecast_zone)
        return {**item,'label': words['today'] if daily and stamp.date()==now.date() else DAYS[lang][stamp.weekday()] if daily else local_time(stamp,clock),
                'icon':icon(item.get('condition','unknown'), daylight(sun,stamp) if not daily else True)}
    hourly=[row(item) for item in snapshot.get('hourly',[]) if datetime.fromisoformat(item['datetime'])>now][:6]
    daily=[row(item,True) for item in snapshot.get('daily',snapshot.get('forecast',[])) if datetime.fromisoformat(item['datetime']).astimezone(forecast_zone).date()>=now.date()][:5]
    def on_date(date):
        return next((item for item in daily if datetime.fromisoformat(item['datetime']).astimezone(forecast_zone).date()==date),{})
    today=on_date(now.date())
    tomorrow=on_date(now.date()+timedelta(days=1))
    words['rain_today']=precipitation_label(today.get('condition'),lang)
    words['rain_tomorrow']=precipitation_label(tomorrow.get('condition'),lang,True)
    snow_by_date=snow_days(snapshot.get('hourly',[]),str(forecast_zone))
    for item in daily:
        date=datetime.fromisoformat(item['datetime']).astimezone(forecast_zone).date().isoformat()
        detail=precipitation_detail(item,snow_by_date.get(date,{}),lang)
        item['precipitation_display']=detail['value'] if detail['numeric'] else fmt(0,' mm',1) if item.get('precipitation')==0 else '—'
    details=detail_cards(snapshot,today,tomorrow,snow_by_date,[now.date().isoformat(),(now.date()+timedelta(days=1)).isoformat()],lang)
    status=words['connecting'] if snapshot.get('connecting') else words['stale'] if snapshot.get('stale') else words['partial'] if any(snapshot.get('failures',{}).values()) else ''
    updated=snapshot.get('source_updated_at')
    return dict(location=location or snapshot.get('friendly_name') or 'Home', clock=local_time(clock_now,clock), date=f"{DAYS[lang][clock_now.weekday()]} {clock_now:%d.%m}",
                condition=CONDITIONS.get(condition,CONDITIONS['unknown'])[0 if lang=='sv' else 1],icon=icon(condition,day),theme=theme,color=PALETTE[theme],
                hourly=hourly,daily=daily,today=today,tomorrow=tomorrow,words=words,status=status,details=details,
                updated=local_time(datetime.fromisoformat(updated).astimezone(forecast_zone),clock) if updated else '—')
