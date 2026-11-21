from tests.fixtures import legacy_store
import tempfile
import unittest
from unittest.mock import Mock

import requests

from service.admin_client import AdminClient, AdminAPIError
from service.menu_assets import MenuSDStore, GEAR_PATH
from service.settings import SettingsStore
from service.state import LiveState
from service.watercan import PlantWorker, WatercanState
from service.web import start_preview
from test_sd_storage import Card
from test_watercan import Response, plant
import test_overlay_timer


class PreferenceAPITests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.store = legacy_store(directory.name)
        self.store.create_admin('api-user', 'test-api-password')
        self.server = start_preview(0, '127.0.0.1', settings=self.store, live_state=LiveState())
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.client = AdminClient(f'http://127.0.0.1:{self.server.server_port}')
        self.client.login('api-user', 'test-api-password')
        self.addCleanup(self.client.close)

    def test_preferences_merge_persist_and_reach_preview(self):
        before = self.store.snapshot()
        self.client.apply({'service': {'overlay_seconds': 7, 'source_rotation_seconds': 23,
                                      'watercan_display_seconds': 12, 'weather_display_seconds': 47},
                           'plants': {'poll_seconds': 120, 'stale_seconds': 240},
                           'display_menu': {'interaction': 'tap_menu', 'gear_visibility': 'always'}})
        public = self.client.settings()
        self.assertEqual(public['plants'], {'poll_seconds': 120, 'stale_seconds': 240, 'retry_seconds': 10})
        self.assertEqual(public['service']['overlay_seconds'], 7)
        preview = self.client.request('GET', '/api/preview?kind=live')
        self.assertEqual((preview['menu_interaction'], preview['gear_visibility']), ('tap_menu', 'always'))
        self.assertEqual((preview['menu_timeout_seconds'], preview['source_rotation_seconds']), (7, 23))
        self.assertEqual((preview['watercan_display_seconds'], preview['weather_display_seconds']), (12, 47))
        after = legacy_store(self.store.root).snapshot()
        for section in ('connections', 'displays', 'media', 'admin'):
            self.assertEqual(after[section], before[section])
        self.assertEqual(after['plants'], public['plants'])
        self.assertEqual(after['service']['watercan_display_seconds'], 12)
        self.assertEqual(after['service']['weather_display_seconds'], 47)

    def test_legacy_defaults_and_partial_duration_save(self):
        config = self.store.snapshot()
        for key in ('watercan_display_seconds', 'weather_display_seconds'):
            config['service'].pop(key)
        self.store.save(config)
        self.assertEqual(self.client.settings()['service']['watercan_display_seconds'], 30)
        self.assertEqual(self.client.settings()['service']['weather_display_seconds'], 30)
        self.client.apply({'service': {'watercan_display_seconds': 60}})
        self.assertEqual(self.client.settings()['service']['weather_display_seconds'], 30)
        before = self.store.snapshot()
        for key in ('watercan_display_seconds', 'weather_display_seconds'):
            for value in (4, 3601, True, 12.5, '30', None):
                with self.subTest(key=key, value=value), self.assertRaises(AdminAPIError):
                    self.client.apply({'service': {key: value}})
                self.assertEqual(self.store.snapshot(), before)

    def test_invalid_or_unknown_preferences_cannot_save_or_echo_supplied_fields(self):
        before = self.store.snapshot()
        patches = [{'private-secret': 1}, {'service': {'overly_seconds': 12}},
                   {'service': {'overlay_seconds': True}},
                   {'plants': {'poll_seconds': True}}, {'plants': {'poll_seconds': 600}},
                   {'plants': {'retry_seconds': 0}}, {'display_menu': {'interaction': 'invalid'}},
                   {'display_menu': {'gear_visibility': 'sometimes'}}, {'display_menu': {'private-secret': 1}},
                   {'connections': {'home_assistant': {'private-secret': 'private-secret'}}},
                   {'source': {'private-secret': 1}}, {'display': {'private-secret': 1}},
                   {'plants': None}]
        for patch in patches:
            with self.subTest(patch=patch), self.assertRaises(AdminAPIError) as error:
                self.client.request('POST', '/api/settings', patch)
            self.assertIn('HTTP 400', str(error.exception))
            self.assertNotIn('private-secret', str(error.exception))
            self.assertEqual(self.store.snapshot(), before)
        display_id = before['displays'][0]['id']
        with self.assertRaises(AdminAPIError):
            self.client.request('POST', f'/api/displays/{display_id}/update', {'unknown': 1})
        self.assertEqual(self.store.snapshot(), before)


class PlantScheduleTests(unittest.TestCase):
    def test_success_failure_recovery_and_stale_boundary(self):
        with tempfile.TemporaryDirectory() as root:
            now = [100]
            state = WatercanState(clock=lambda: now[0])
            settings = Mock()
            settings.snapshot.return_value = {'connections': {'home_assistant': {'url': 'http://ha.test'}},
                                              'plants': {'poll_seconds': 300, 'stale_seconds': 600, 'retry_seconds': 10}}
            session = Mock(); session.get.return_value = Response([plant(1)])
            worker = PlantWorker(settings, state, root, session, clock=lambda: now[0])
            self.assertEqual(worker.poll_cycle(), 300)
            session.get.side_effect = requests.ConnectionError()
            now[0] = 699
            self.assertEqual(worker.poll_cycle(), 10)
            self.assertFalse(state.snapshot()['stale'])
            now[0] = 700
            self.assertTrue(state.snapshot()['stale'])
            self.assertEqual(state.snapshot()['plants'][0]['severity'], 'ok')
            session.get.side_effect = None
            session.get.return_value = Response([plant(1, 'unavailable')])
            self.assertEqual(worker.poll_cycle(), 300)
            self.assertFalse(state.snapshot()['stale'])
            self.assertEqual(state.snapshot()['plants'][0]['messages'], ['Unavailable'])
            settings.snapshot.return_value['plants']['stale_seconds'] = 900
            worker.refresh_settings()
            self.assertTrue(worker.wake.is_set())
            self.assertEqual(state.stale_seconds, 900)


class NativeInformationTests(unittest.TestCase):
    def test_tap_gear_and_expiry_have_distinct_content(self):
        fixture = test_overlay_timer.OverlayTimerTests()
        worker, display = fixture.worker()
        worker.overlay_values['panel'].update({15: 'Overview', 16: 'Provider', 17: '1:00 / 2:00'})
        worker.show_overlay(display, True)
        hidden = fixture.hidden(worker)
        self.assertFalse(hidden[10]); self.assertFalse(hidden[17]); self.assertFalse(hidden[7])
        self.assertTrue(all(hidden[i] for i in (9, 12, 13, 14, 15, 16, 6)))
        worker.show_overlay(display, True, mode='controls')
        hidden = fixture.hidden(worker)
        self.assertFalse(hidden[12]); self.assertFalse(hidden[6]); self.assertTrue(hidden[10]); self.assertTrue(hidden[7])
        worker.show_overlay(display, False)
        self.assertTrue(all(fixture.hidden(worker)[i] for i in (6, 7, 8, 9, 10, 11, 12, 13, 14, 17)))
        worker.config['display_menu'] = {'gear_visibility': 'always', 'interaction': 'tap_menu'}
        worker.show_overlay(display, False)
        self.assertFalse(fixture.hidden(worker)[7])
        worker.show_overlay(display, True)
        self.assertFalse(fixture.hidden(worker)[12])
        worker.show_overlay(display, True, mode='info')
        self.assertTrue(fixture.hidden(worker)[12])

    def test_gear_uses_fast_queue_and_sd_assets_are_reused(self):
        worker, display = test_overlay_timer.OverlayTimerTests().worker()
        for object_id in (7, 8):
            worker.on_message(None, None, Mock(topic=f'hasp/test/state/p1b{object_id}', payload=b'{"event":"up"}'))
            self.assertEqual(worker.menu_requests.get_nowait(), (display, 'controls:1'))
        card = Card(); card.files['/poster/user.png'] = b'user data'
        store = MenuSDStore(card, 'http://panel')
        self.assertEqual(store.ensure_gear(), GEAR_PATH)
        writes = len([call for call in card.calls if call[0] == 'post'])
        self.assertEqual(store.ensure_gear(), GEAR_PATH)
        self.assertEqual(len([call for call in card.calls if call[0] == 'post']), writes)
        self.assertEqual(card.files['/poster/user.png'], b'user data')
