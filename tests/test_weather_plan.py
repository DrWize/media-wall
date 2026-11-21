from tests.fixtures import legacy_store
import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.request import Request, urlopen
from urllib.error import HTTPError
import requests
from service.weather import WeatherState, WeatherWorker, normalize, STOCKHOLM
from service.weather_view import present, local_time, daylight, CONDITIONS, icon
from service.weather_assets import WeatherSDStore, WeatherAssets, ROOT
from service.settings import SettingsStore
from service.state import LiveState
from service.web import start_preview
from service.admin_client import AdminClient
from tests.test_sd_storage import Card, SDStorageError

class ScheduleTests(unittest.TestCase):
    def test_immediate_independent_schedule_partial_retention_retry_and_recovery(self):
        now=[0];store=Mock();store.snapshot.return_value={'connections':{'home_assistant':{'url':'http://ha','token':'secret'}},'displays':[{'idle_weather_entity':'weather.home'}]}
        state=WeatherState(lambda:now[0]);session=Mock();fail=set();calls=[]
        def response(section):
            calls.append((now[0],section))
            if section in fail: raise requests.ConnectionError()
            result=Mock();result.json.return_value={'state':'sunny','attributes':{'temperature':12,'wind_speed_unit':'m/s'}} if section=='current' else {'state':'above_horizon','attributes':{}} if section=='sun' else {'service_response':{'weather.home':{'forecast':[{'datetime':'2026-10-07T12:00:00Z','temperature':14,'precipitation':0}]}}}
            return result
        session.get.side_effect=lambda url,**kwargs:response('sun' if url.endswith('sun.sun') else 'current')
        session.post.side_effect=lambda url,**kwargs:response(kwargs['json']['type'])
        worker=WeatherWorker(store,state,session,lambda:now[0]);worker.poll();self.assertEqual(len(calls),4)
        now[0]=180;worker.poll();self.assertEqual(len(calls),4);self.assertFalse(state.snapshot('weather.home')['stale'])
        now[0]=1799;worker.poll();self.assertEqual(len(calls),4)
        now[0]=1800;fail.add('hourly');worker.poll();self.assertEqual(len(calls),8)
        value=state.snapshot('weather.home');self.assertEqual(value['hourly'][0]['temperature'],14);self.assertTrue(value['failures']['hourly']);self.assertFalse(value['stale'])
        now[0]=2100;worker.poll();self.assertEqual(calls[-1],(2100,'hourly'));self.assertFalse(state.snapshot('weather.home')['stale'])
        now[0]=2101;self.assertTrue(state.snapshot('weather.home')['section_stale']['hourly']);self.assertFalse(state.snapshot('weather.home')['section_stale']['current'])
        fail.clear();now[0]=2400;worker.poll();self.assertFalse(state.snapshot('weather.home')['stale']);self.assertFalse(state.snapshot('weather.home')['failures']['hourly'])
        self.assertEqual(sum(section=='daily' for _,section in calls),2)
        fail.add('current');now[0]=3600;worker.poll();value=state.snapshot('weather.home')
        self.assertEqual(value['temperature'],12);self.assertTrue(value['failures']['current']);self.assertEqual(value['sections']['daily'],3600)
        fail.clear();now[0]=3900;worker.poll();self.assertFalse(state.snapshot('weather.home')['failures']['current'])

    def test_units_missing_zero_and_secrets(self):
        value=normalize({'state':'rainy','last_updated':'2026-10-07T08:00:00Z','attributes':{'temperature':50,'temperature_unit':'°F','wind_speed':36,'wind_speed_unit':'km/h','wind_gust_speed':0,'humidity':0,'uv_index':0,'apparent_temperature':32,'latitude':59,'token':'private','precipitation_unit':'in'}},[{'datetime':'2026-10-07T09:00:00Z','precipitation':1,'precipitation_probability':0,'temperature':32,'wind_speed':0}])
        self.assertEqual(value['temperature'],10);self.assertEqual(value['apparent_temperature'],0);self.assertEqual(value['wind_speed'],10);self.assertEqual(value['wind_gust_speed'],0)
        self.assertEqual(value['forecast'][0]['precipitation'],25.4);self.assertEqual(value['forecast'][0]['precipitation_probability'],0);self.assertNotIn('latitude',value);self.assertNotIn('token',value)
        self.assertIsNone(value['wind_bearing']);self.assertEqual(value['precipitation_unit'],'mm')

class PresentationTests(unittest.TestCase):
    def test_daily_rain_uses_exact_stockholm_dates_and_preserves_missing_zero(self):
        from service.idle_pages import weather_text
        snapshot={'daily':[
            {'datetime':'2026-10-24T22:30:00Z','condition':'rainy','precipitation':0},
            {'datetime':'2026-10-25T23:30:00Z','condition':'rainy','precipitation':7.3},
            {'datetime':'2026-10-26T23:30:00Z','condition':'rainy','precipitation':2.1}],
            'hourly':[{'datetime':'2026-10-25T01:30:00Z','condition':'rainy','precipitation':99}]}
        now=datetime.fromisoformat('2026-10-25T00:30:00Z')
        for language,titles in [('sv',('Nederbörd idag','Regn imorgon')),('en',('Precipitation today','Rain tomorrow'))]:
            text=weather_text(snapshot,now,{'language':language})
            self.assertEqual((text[174].replace('\n',' '),text[175].replace('\n',' ')),titles)
            self.assertEqual((text[184].replace('\n',' '),text[185]),('No precipitation expected' if language=='en' else 'Ingen nederbörd väntas','7.3 mm'))
        # Midnight advances from cached calendar days despite the 25-hour DST day.
        advanced=weather_text(snapshot,datetime.fromisoformat('2026-10-25T23:01:00Z'))
        self.assertEqual((advanced[184],advanced[185]),('7.3 mm','2.1 mm'))
        snapshot['daily'].pop(0)
        missing=weather_text(snapshot,now)
        self.assertEqual((missing[184].replace('\n',' '),missing[185]),('Ej tillgängligt','7.3 mm'))
        snapshot['daily'][0]['precipitation']=None
        self.assertEqual(weather_text(snapshot,now)[185].replace('\n',' '),'Ej tillgängligt')

    def test_precipitation_labels_follow_each_daily_condition(self):
        from service.idle_pages import weather_text, make_pages
        cases = [('rainy','Rain','Regn'),('pouring','Rain','Regn'),('lightning-rainy','Rain','Regn'),
                 ('snowy','Snow','Snö'),('snowy-rainy','Sleet','Snöblandat'),('hail','Hail','Hagel'),
                 ('cloudy','Precipitation','Nederbörd'),('lightning','Precipitation','Nederbörd'),
                 ('unknown','Precipitation','Nederbörd'),('custom','Precipitation','Nederbörd')]
        now=datetime.fromisoformat('2026-10-25T00:30:00Z')
        for condition,en,sv in cases:
            snapshot={'condition':'sunny','temperature':30,'daily':[
                {'datetime':'2026-10-24T22:30:00Z','condition':condition,'precipitation':0},
                {'datetime':'2026-10-25T23:30:00Z','condition':'hail','precipitation':7.3}]}
            for language,name,next_label in [('en',en,'Hail tomorrow'),('sv',sv,'Hagel imorgon')]:
                words=present(snapshot,{'language':language},now=now)['words']
                self.assertEqual(words['rain_today'],name+(' today' if language=='en' else ' idag'))
                self.assertEqual(words['rain_tomorrow'],next_label)
                text=weather_text(snapshot,now,{'language':language})
                self.assertEqual(text[174].replace('\n',' '),'Precipitation today' if language=='en' else 'Nederbörd idag')
                self.assertEqual((text[184].replace('\n',' '),text[185]),('No precipitation expected' if language=='en' else 'Ingen nederbörd väntas','7.3 mm'))
            advanced=present(snapshot,{'language':'en'},now=datetime.fromisoformat('2026-10-25T23:01:00Z'))
            self.assertEqual(advanced['words']['rain_today'],'Hail today')
            self.assertEqual(advanced['words']['rain_tomorrow'],'Precipitation tomorrow')
        self.assertEqual(present({}, {'language':'en'},now=now)['words']['rain_today'],'Precipitation today')
        for width,height in [(480,800),(800,480)]:
            objects={obj['id']:obj for obj in make_pages(width,height)}
            for label,value,card in [(174,184,164),(175,185,165)]:
                self.assertLessEqual(objects[label]['y']+objects[label]['h'],objects[value]['y'])
                self.assertLessEqual(objects[value]['y']+objects[value]['h'],objects[card]['y']+objects[card]['h'])

    def test_clocks_languages_midnight_noon_and_stockholm_dst(self):
        for hour,expected in [(0,'12:05 AM'),(12,'12:05 PM'),(23,'11:05 PM')]:
            now=datetime(2026,10,7,hour,5,tzinfo=STOCKHOLM);self.assertEqual(local_time(now,'12h'),expected);self.assertEqual(local_time(now),f'{hour:02}:05')
        for stamp,expected in [('2026-03-29T00:30:00Z','01:30'),('2026-03-29T01:30:00Z','03:30'),('2026-10-25T00:30:00Z','02:30'),('2026-10-25T01:30:00Z','02:30')]:
            result=present({},now=datetime.fromisoformat(stamp));self.assertEqual(result['clock'],expected)
        self.assertEqual(present({'condition':'rainy'},{'language':'sv'})['condition'],'Regn');self.assertEqual(present({'condition':'rainy'},{'language':'en'})['condition'],'Rain')
    def test_cached_advancement_dates_sun_and_all_condition_assets(self):
        snapshot={'condition':'sunny','sun':{'above_horizon':True,'next_setting':'2026-10-07T16:00:00Z','next_rising':'2026-10-08T05:00:00Z'},'hourly':[{'datetime':f'2026-10-07T{hour:02}:00:00Z','condition':'sunny','temperature':10} for hour in range(12,24)],'daily':[{'datetime':f'2026-10-{d:02}T10:00:00Z','condition':'rainy'} for d in range(7,13)]}
        a=present(snapshot,now=datetime.fromisoformat('2026-10-07T12:00:00Z'));b=present(snapshot,now=datetime.fromisoformat('2026-10-07T16:01:00Z'))
        self.assertEqual(len(a['hourly']),6);self.assertEqual(a['hourly'][0]['label'],'15:00');self.assertEqual(b['theme'],'night');self.assertEqual(a['theme'],'sun')
        c=present(snapshot,now=datetime.fromisoformat('2026-10-07T22:01:00Z'));self.assertEqual(c['daily'][0]['label'],'Idag');self.assertEqual(c['daily'][0]['datetime'],'2026-10-08T10:00:00Z')
        for condition in [*CONDITIONS,'not-a-condition']:
            for day in (True,False):
                name=icon(condition,day)
                for category in ('static','animated'): self.assertTrue((ROOT/category/(name+'.svg')).is_file())
                for size in (24,40,112):self.assertTrue((ROOT/'png'/f'{name}-{size}.png').is_file())
    def test_sd_namespace_reuse_restart_and_missing_icons(self):
        card=Card();card.files['/poster/user.png']=b'preserve';store=WeatherSDStore(card,'http://panel');path=store.ensure(b'icon')
        self.assertTrue(path.startswith('/poster/weather-'));count=len(card.calls);store.ensure(b'icon');self.assertEqual(len(card.calls),count)
        reopened=WeatherSDStore(card,'http://panel');reopened.ensure(b'icon');self.assertFalse(any(call[0]=='delete' for call in card.calls));self.assertEqual(card.files['/poster/user.png'],b'preserve')
        card.files.pop(path)
        reopened.loaded=False;self.assertEqual(reopened.ensure(b'icon'),path);self.assertIn(path,card.files)
        card.mounted=False
        with self.assertRaises(SDStorageError):WeatherSDStore(card,'http://panel').ensure(b'other')
        assets=WeatherAssets('http://unused');assets.store=Mock();assets.store.ensure.side_effect=SDStorageError('missing');assets.pending.add('day-112');assets._run();self.assertFalse(assets.paths);self.assertIn('day-112',assets.retry)

class WeatherAccessTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory();self.addCleanup(temp.cleanup);self.settings=legacy_store(temp.name)
        self.settings.create_admin('admin','long-password-test')
        self.settings.update_from_public({'displays':[{'id':'weatherweb','type':'web','name':'Web','source_ids':None,'idle_weather_entity':'weather.home','weather_location_name':'Solna'}]})
        self.live=LiveState();self.live.weather.put('weather.home',normalize({'state':'sunny','attributes':{'temperature':0,'latitude':59,'token':'private'}},[]))
        self.server=start_preview(port=0,host='127.0.0.1',settings=self.settings,live_state=self.live);self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
        self.base=f'http://127.0.0.1:{self.server.server_port}';self.cookie='wall_weatherweb='+self.settings.snapshot()['displays'][0]['web_token']
    def get(self,path,cookie=''):
        return urlopen(Request(self.base+path,headers={'Cookie':cookie}),timeout=4).read()
    def test_authorization_bound_entity_no_credentials_and_revocation(self):
        path='/api/wall/weatherweb/weather'
        with self.assertRaises(HTTPError) as caught:self.get(path)
        self.assertEqual(caught.exception.code,403)
        body=json.loads(self.get(path+'?entity=weather.other',self.cookie));self.assertEqual(body['data']['temperature'],0);self.assertEqual(body['location'],'Solna');self.assertNotIn('latitude',str(body));self.assertNotIn('private',str(body))
        with self.assertRaises(HTTPError) as caught:self.get('/api/settings',self.cookie)
        self.assertEqual(caught.exception.code,401)
        self.settings.rotate_web_token('weatherweb')
        with self.assertRaises(HTTPError) as caught:self.get(path,self.cookie)
        self.assertEqual(caught.exception.code,403)
    def test_admin_persistence_defaults_and_invalid_preferences(self):
        self.assertEqual(self.settings.public()['weather'],{'language':'sv','clock_format':'24h'})
        admin=AdminClient(self.base);admin.login('admin','long-password-test');self.addCleanup(admin.close)
        admin.apply({'weather':{'language':'en','clock_format':'12h'}})
        result=admin.request('POST','/api/displays/weatherweb/update',{'weather_location_name':'Solna test','idle_weather_entity':'weather.new'})
        self.assertEqual(result['display']['weather_location_name'],'Solna test');self.assertEqual(result['display']['idle_weather_entity'],'weather.new')
        self.assertEqual(legacy_store(self.settings.root).public()['weather'],{'language':'en','clock_format':'12h'})
        result=json.loads(self.get('/api/wall/weatherweb/weather',self.cookie));self.assertEqual(result['settings']['language'],'en')
        for value in ({'language':'xx'},{'clock_format':'12'},{'coordinates':'private'}):
            with self.assertRaises(ValueError):self.settings.update_from_public({'weather':value})
        self.settings.update_from_public({'display':{'idle_weather_entity':''}})
        with self.assertRaises(HTTPError) as caught:self.get('/api/wall/weatherweb/weather',self.cookie)
        self.assertEqual(caught.exception.code,403)
