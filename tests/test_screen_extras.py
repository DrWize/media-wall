import copy
import json
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests
from tests.fixtures import legacy_store
from service.settings import SettingsStore, display_feature_enabled
from service.state import LiveState
from service.web import start_preview
from service.weather import WeatherWorker
from service.watercan import PlantWorker


class ExtrasTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = legacy_store(self.temp.name)
        self.store.create_admin('fixture', 'fixture-password')
        config = self.store.snapshot()
        first = config['displays'][0]
        first.update(type='web', modules=['media', 'watercan'], idle_weather_entity='weather.home',
                     weather_location_name='Solna', clock_timezone='Europe/Stockholm')
        second = copy.deepcopy(first)
        second.update(id='second-screen', name='Second', node='', web_token='x' * 40)
        config['displays'].append(second)
        self.store.save(config)
        self.state = LiveState()
        self.state.update([{'id': config['media']['sources'][0]['id'], 'title': 'Movie', 'state': 'playing'}])
        self.server = start_preview(0, '127.0.0.1', settings=self.store, live_state=self.state)
        self.url = 'http://127.0.0.1:' + str(self.server.server_port)
        self.admin = requests.Session()
        auth = self.admin.post(self.url + '/api/auth/login', json={'username': 'fixture', 'password': 'fixture-password'}).json()
        self.admin.headers['X-CSRF-Token'] = auth['csrf']
        self.first = self.store.snapshot()['displays'][0]

    def tearDown(self):
        self.admin.close()
        self.server.shutdown()
        self.server.server_close()
        self.temp.cleanup()

    def update(self, payload):
        response = self.admin.post(self.url + '/api/displays/' + self.first['id'] + '/update', json=payload)
        response.raise_for_status()
        return response.json()['display']

    def wall(self, operation):
        return requests.get(self.url + '/api/wall/' + self.first['id'] + '/' + operation,
                            cookies={'wall_' + self.first['id']: self.first['web_token']})

    def test_disable_enable_remove_persistence_and_other_screen(self):
        before = self.store.snapshot()
        self.assertTrue(display_feature_enabled(self.first, 'plants'))
        self.assertTrue(display_feature_enabled(self.first, 'weather'))
        self.update({'plants_enabled': False, 'weather_enabled': False})
        disabled = self.store.snapshot()['displays'][0]
        self.assertEqual(disabled['idle_weather_entity'], 'weather.home')
        self.assertEqual(disabled['weather_location_name'], 'Solna')
        self.assertIn('watercan', disabled['modules'])
        state = self.wall('state').json()
        self.assertEqual(state['modules'], ['media'])
        self.assertFalse(state['weather_enabled'])
        self.assertEqual(state['selected']['title'], 'Movie')
        for endpoint in ('weather', 'watercan', 'plant-thumbnail?entity=plant.one'):
            self.assertEqual(self.wall(endpoint).status_code, 403)
        for key in ('id', 'web_token', 'source_ids', 'clock_timezone'):
            self.assertEqual(disabled.get(key), self.first.get(key))
        self.assertEqual(self.store.snapshot()['displays'][1], before['displays'][1])
        self.assertEqual(SettingsStore(self.temp.name, environ={}).snapshot()['displays'][0], disabled)
        self.update({'plants_enabled': True, 'weather_enabled': True})
        for endpoint in ('watercan', 'weather'):
            self.assertEqual(self.wall(endpoint).status_code, 200)
        self.update({'modules': ['media'], 'plants_enabled': False, 'weather_enabled': False,
                     'idle_weather_entity': '', 'weather_location_name': ''})
        removed = self.store.snapshot()['displays'][0]
        self.assertFalse(display_feature_enabled(removed, 'plants'))
        self.assertFalse(display_feature_enabled(removed, 'weather'))
        self.assertEqual(removed['weather_location_name'], '')
        self.update({'modules': ['media', 'watercan'], 'plants_enabled': True,
                     'idle_weather_entity': 'weather.other', 'weather_enabled': True})
        self.assertTrue(self.wall('state').json()['weather_enabled'])
        stable = self.store.snapshot()
        response = self.admin.post(self.url + '/api/displays/' + self.first['id'] + '/update', json={'weather_enabled': 'false'})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.store.snapshot(), stable)

    def test_worker_demand_and_discovery_failure(self):
        session = Mock()
        worker = WeatherWorker(self.store, self.state.weather, session=session)
        config = self.store.snapshot()
        for d in config['displays']:
            d.update(plants_enabled=False, weather_enabled=False)
        self.store.save(config)
        worker.poll()
        session.get.assert_not_called()
        session.post.assert_not_called()
        config['displays'][1]['weather_enabled'] = True
        self.store.save(config)
        session.get.side_effect = requests.ConnectionError('fixture')
        worker.poll()
        urls = [call.args[0] for call in session.get.call_args_list]
        self.assertTrue(any(url.endswith('/api/states/weather.home') for url in urls))
        self.assertFalse(display_feature_enabled(config['displays'][0], 'weather'))
        stable = self.store.snapshot()
        with patch('service.web.requests.get', side_effect=requests.ConnectionError('secret')):
            response = self.admin.get(self.url + '/api/settings/extras')
        self.assertEqual(response.status_code, 502)
        self.assertNotIn('secret', response.text)
        self.assertEqual(self.store.snapshot(), stable)
        config['displays'][1]['weather_enabled'] = False
        self.store.save(config)
        plants = PlantWorker(self.store, self.state.watercan, self.temp.name)
        plants.poll_cycle = Mock()
        plants.wake = Mock()
        plants.wake.wait.side_effect = lambda seconds: plants.stop.set()
        plants._run()
        plants.poll_cycle.assert_not_called()
        plants.session = Mock()
        plants.download_photos([{'entity_id': 'plant.one'}], {}, config['connections']['home_assistant'], 1)
        plants.session.get.assert_not_called()

    def test_weather_disable_during_current_fetch_stops_remaining_sections(self):
        config = self.store.snapshot()
        config['displays'][0]['weather_enabled'] = False
        self.store.save(config)
        session = Mock()
        def disable_during_fetch(*args, **kwargs):
            config['displays'][1]['weather_enabled'] = False
            self.store.save(config)
            response = Mock()
            response.json.return_value = {'state': 'sunny', 'attributes': {'temperature': 8}}
            return response
        session.get.side_effect = disable_during_fetch
        worker = WeatherWorker(self.store, self.state.weather, session=session)
        worker.poll()
        self.assertEqual(session.get.call_count, 1)
        session.post.assert_not_called()

    def test_installer_status_and_display_only_rejection(self):
        path = '/downloads/MediaWallDisplay-Setup.exe'
        token = {'wall_' + self.first['id']: self.first['web_token']}
        self.assertEqual(requests.get(self.url + path).status_code, 401)
        self.assertEqual(requests.get(self.url + path, cookies=token).status_code, 401)
        self.assertNotIn('desktop_installer_available', requests.get(self.url + '/api/auth/status', cookies=token).json())
        with patch('service.web.Path.is_file', return_value=True):
            self.assertTrue(self.admin.get(self.url + '/api/auth/status').json()['desktop_installer_available'])
        with patch('service.web.Path.is_file', return_value=False):
            self.assertFalse(self.admin.get(self.url + '/api/auth/status').json()['desktop_installer_available'])
        with patch('service.web.requests.get') as get, requests.Session() as anonymous:
            self.assertEqual(anonymous.get(self.url + '/api/settings/extras', cookies=token).status_code, 401)
            get.assert_not_called()
