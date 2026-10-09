import io
import json
import tempfile
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image
from service.admin_client import AdminClient
from service.native_menu import menu_objects
from service.settings import SettingsStore
from service.state import LiveState
from service.web import start_preview


class MenuParityTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.settings = SettingsStore(temp.name)
        self.settings.create_admin(self.settings.setup_code_for_startup(), 'admin', 'menu-test-password')
        config = self.settings.snapshot()
        config['service'].update(overlay_seconds=7, source_rotation_seconds=23,
                                 watercan_display_seconds=12, weather_display_seconds=47)
        config['displays'] = [{'id': 'weatherweb', 'type': 'web', 'name': 'Test wall',
                               'source_ids': [config['media']['sources'][0]['id']], 'modules': ['media', 'watercan'],
                               'idle_weather_entity': 'weather.home', 'weather_location_name': 'Solna'}]
        self.settings.save(config)
        self.live = LiveState()
        self.source = self.settings.snapshot()['media']['sources'][0]['id']
        self.live.update([{'id': self.source, 'title': 'Assigned'}, {'id': 'other', 'title': 'Unassigned'}])
        self.server = start_preview(0, '127.0.0.1', settings=self.settings, live_state=self.live)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f'http://127.0.0.1:{self.server.server_port}'
        self.admin = AdminClient(self.base)
        self.admin.login('admin', 'menu-test-password')
        self.addCleanup(self.admin.close)
        self.before = self.settings.snapshot()
        self.cookie = 'wall_weatherweb=' + self.before['displays'][0]['web_token']

    def test_preview_assignment_timings_and_no_settings_mutation(self):
        all_sources = self.admin.request('GET', '/api/preview?kind=live')
        self.assertEqual(len(all_sources['sources']), 2)
        selected = self.admin.request('GET', '/api/preview?kind=live&display_id=weatherweb&selected=other&next=1')
        self.assertEqual([s['id'] for s in selected['sources']], [self.source])
        self.assertEqual(selected['selected']['id'], self.source)
        self.assertEqual(selected['modules'], ['media', 'watercan'])
        self.assertTrue(selected['weather_enabled'])
        self.assertEqual((selected['menu_timeout_seconds'], selected['source_rotation_seconds']), (7, 23))
        self.assertEqual((selected['watercan_display_seconds'], selected['weather_display_seconds']), (12, 47))
        self.assertEqual(self.settings.snapshot(), self.before)
        simulation = self.admin.request('GET', '/api/preview?kind=simulation&display_id=removed')
        self.assertFalse(simulation['weather_enabled'])
        self.assertEqual(simulation['modules'], ['media'])
        with self.assertRaises(Exception) as caught:
            self.admin.request('GET', '/api/preview?kind=live&display_id=removed')
        self.assertIn('404', str(caught.exception))

    def test_weather_authorization_and_same_wall_shape(self):
        with urlopen(Request(self.base + '/api/wall/weatherweb/state', headers={'Cookie': self.cookie})) as response:
            state = json.load(response)
        self.assertEqual((state['watercan_display_seconds'], state['weather_display_seconds']), (12, 47))
        weather = self.admin.request('GET', '/api/weather?display_id=weatherweb')
        request = Request(self.base + '/api/wall/weatherweb/weather', headers={'Cookie': self.cookie})
        with urlopen(request) as response:
            wall = json.load(response)
        self.assertEqual(weather, wall)
        self.assertEqual(set(weather), {'data', 'settings', 'location'})
        for cookie in ('', self.cookie):
            with self.assertRaises(HTTPError) as caught:
                urlopen(Request(self.base + '/api/weather?display_id=weatherweb', headers={'Cookie': cookie}))
            self.assertEqual(caught.exception.code, 401)

    def test_public_icons_menu_and_restricted_paths(self):
        for size in (16, 32, 180, 192, 512):
            with urlopen(self.base + f'/app-icons/icon-{size}.png') as response:
                self.assertEqual(response.headers['Content-Type'], 'image/png')
                self.assertIn('public', response.headers['Cache-Control'])
                with Image.open(io.BytesIO(response.read())) as image:
                    self.assertEqual(image.size, (size, size))
        with urlopen(self.base + '/app-icons/favicon.ico') as response:
            with Image.open(io.BytesIO(response.read())) as image:
                self.assertEqual(image.ico.sizes(), {(16, 16), (32, 32), (48, 48)})
        with urlopen(self.base + '/display-menu.js') as response:
            self.assertIn(b'MediaWallMenuSpec', response.read())
        with self.assertRaises(HTTPError) as caught:
            urlopen(self.base + '/app-icons/master.png')
        self.assertEqual(caught.exception.code, 404)

    def test_native_tabs_current_and_bounds(self):
        for width, height in ((480, 800), (800, 480)):
            for page in (1, 3, 4):
                objects = menu_objects(page, width, height, watercan=True, weather=True)
                tabs = [o for o in objects if o.get('text') in ('Media', 'Plants', 'Weather')]
                self.assertEqual([o['text'] for o in tabs], ['Media', 'Plants', 'Weather'])
                self.assertEqual([o['text'] for o in tabs if not o['enabled']], [{1: 'Media', 3: 'Plants', 4: 'Weather'}[page]])
                current = next(o for o in tabs if not o['enabled'])
                self.assertEqual(current['text_color4'], '#94d4be')
                self.assertEqual(current['border_width4'], 1)
                close = next(o for o in objects if o['id'] == 6)
                self.assertEqual(close['bg_color'], '#212421')
                self.assertEqual(close['bg_grad_dir'], 0)
                for button in objects[1:]:
                    self.assertLessEqual(button['y'] + button['h'], height)
                    self.assertLessEqual(button['x'] + button['w'], width)
