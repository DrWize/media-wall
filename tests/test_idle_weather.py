from tests.fixtures import legacy_store
import copy
from datetime import datetime
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from PIL import ImageFont

import requests
from service.app import DisplayService
from service.idle_pages import IdlePages, make_pages, weather_text
from service.settings import SettingsStore
from service.state import LiveState
from service.watercan_panel import WatercanPanel
from service.weather import normalize, WeatherState, WeatherWorker, STOCKHOLM


class WeatherTests(unittest.TestCase):
    def test_native_clock_font_fits_without_ellipsis_in_both_clock_formats(self):
        font_path = Path(__file__).resolve().parents[1]/'service/native_fonts/wall-digits.ttf'
        for width, height in ((480, 800), (800, 480)):
            objects = {obj['id']: obj for obj in make_pages(width, height)}
            for key, texts in ((10, ('00:00', '23:59', '12:59 AM', '12:59 PM')),
                               (12, ('-28°', '14°', '--°'))):
                obj = objects[key]
                font = ImageFont.truetype(str(font_path), int(obj['text_font'].rsplit('_', 1)[1]))
                ascent, descent = font.getmetrics()
                self.assertLessEqual(ascent+descent, obj['h'])
                for text in texts:
                    self.assertLess(font.getlength(text), obj['w'])

    def test_normalization_missing_values_and_local_forecast_day(self):
        value = normalize({'state': 'sunny', 'attributes': {'temperature': float('nan'), 'humidity': True,
                          'temperature_unit': '°C', 'token': 'secret'}}, [
            {'datetime': '2026-10-06T10:00:00+00:00', 'temperature': 11},
            {'datetime': '2026-10-07T10:00:00+00:00', 'temperature': 14, 'templow': 7},
            {'datetime': '2026-10-08T10:00:00'}, {'datetime': 'bad'}])
        self.assertIsNone(value['temperature']); self.assertIsNone(value['humidity'])
        self.assertNotIn('token', value); self.assertEqual(len(value['forecast']), 2)
        text = weather_text({**value, 'connecting': False, 'stale': False}, datetime(2026, 10, 7, 0, 10, tzinfo=STOCKHOLM))
        self.assertEqual(text[20],'Idag'); self.assertEqual(text[110],'7°'); self.assertEqual(text[120],'14°'); self.assertEqual(text[21],'--')
        self.assertEqual(text[10], '00:10')

    def test_outage_retains_snapshot_and_marks_stale(self):
        clock = [1000]; state = WeatherState(lambda: clock[0])
        self.assertTrue(state.snapshot('weather.home')['connecting'])
        state.put('weather.home', normalize({'state': 'sunny', 'attributes': {'temperature': 12}}, []))
        snapshot = state.snapshot('weather.home'); snapshot['temperature'] = 99
        clock[0] += 181
        self.assertFalse(state.snapshot('weather.home')['stale'])
        clock[0] += 1920
        self.assertTrue(state.snapshot('weather.home')['stale'])
        self.assertEqual(state.snapshot('weather.home')['temperature'], 12)

    def test_worker_deduplicates_entities_and_isolates_forecast_failure(self):
        store = Mock(); store.snapshot.return_value = {'connections': {'home_assistant': {'url': 'http://ha', 'token': 'private'}},
            'displays': [{'idle_weather_entity': 'weather.home'}, {'idle_weather_entity': 'weather.home'}]}
        session = Mock(); session.get.return_value.json.return_value = {'state': 'cloudy', 'attributes': {'temperature': 15}}
        session.post.side_effect = requests.ConnectionError()
        state = WeatherState(); worker = WeatherWorker(store, state, session)
        worker.poll(); self.assertEqual(session.get.call_count, 2)
        self.assertEqual(state.snapshot('weather.home')['temperature'], 15)
        self.assertTrue(state.snapshot('weather.home')['forecast_failed'])
        session.get.side_effect = requests.ConnectionError(); worker.poll()
        self.assertEqual(state.snapshot('weather.home')['temperature'], 15)
        self.assertFalse(session.get.call_args.kwargs['allow_redirects'])

    def test_layout_bounds_and_distinct_forecast_rows(self):
        for width, height in [(480, 800), (800, 480)]:
            pages = make_pages(width, height)
            for obj in pages:
                if 'x' not in obj: continue
                self.assertGreaterEqual(obj['x'], 0); self.assertGreaterEqual(obj['y'], 0)
                self.assertLessEqual(obj['x']+obj['w'], width)
                self.assertLessEqual(obj['y']+obj['h'], height)
            by_id={obj['id']:obj for obj in pages}
            for key in (1, 10, 11):
                self.assertEqual(by_id[key]['align'], 'center')
                self.assertEqual(by_id[key]['x']*2+by_id[key]['w'], width)
            self.assertLessEqual(by_id[11]['y']+by_id[11]['h'],by_id[17]['y'])
            self.assertLessEqual(by_id[90]['y']+by_id[90]['h'],by_id[18]['y'])
            self.assertLessEqual(by_id[24]['y']+by_id[24]['h'],by_id[2]['y'])
            rows = [obj for obj in pages if 20 <= obj['id'] <= 25]
            self.assertTrue(all(a['y']+a['h'] <= b['y'] for a,b in zip(rows, rows[1:])))

    def test_layout_creation_uses_small_panel_json_batches(self):
        import json
        worker = DisplayService.__new__(DisplayService)
        worker.upload = Mock(); worker.command = Mock(); worker.watercan_panel = Mock()
        worker.idle_pages = Mock(); worker.watercan_panel.active.return_value = False
        from tests.test_sd_storage import Card
        worker.session = Card()
        worker.deploy_layout({'name': 'Panel', 'url': 'http://panel', 'modules': ['media', 'watercan'], 'idle_weather_entity': 'weather.home'},
                             {'width': 480, 'height': 800})
        batches = [json.loads(call.args[2]) for call in worker.command.call_args_list if call.args[1] == 'json']
        self.assertTrue(batches); self.assertTrue(all(len(batch) <= 4 for batch in batches))
        objects = [obj for batch in batches for obj in batch]
        for page, object_id in [(1, 19), (3, 1), (3, 10), (4, 12), (4, 15)]:
            self.assertTrue(any(obj['page'] == page and obj['id'] == object_id for obj in objects))
        current_media = next(obj for obj in objects if obj['page'] == 1 and obj['id'] == 19)
        self.assertEqual(current_media['text_color4'], '#94d4be')
        self.assertFalse(any(obj['page'] == 1 and obj['id'] == 1 for obj in objects))


class IdlePagesTests(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.owner = Mock(); self.owner.config={}; self.owner.live_state = LiveState(); self.owner.overlay = {}; self.owner.stale = False
        self.owner.watercan_panel = WatercanPanel(self.owner, self.owner.live_state.watercan)
        self.owner.watercan_panel.begin = Mock(); self.owner.watercan_panel.render = Mock()
        self.display = {'id': 'one', 'name': 'One', 'url':'http://unused', 'modules': ['media', 'watercan'], 'idle_weather_entity': 'weather.home'}
        self.profile = {'width': 480, 'height': 800}
        self.owner.current_profiles = {'One': self.profile}
        self.asset_patch=__import__('unittest.mock',fromlist=['patch']).patch('service.idle_pages.WeatherAssets');self.asset_patch.start().return_value.request.return_value={};self.addCleanup(self.asset_patch.stop)
        self.idle = IdlePages(self.owner, self.owner.live_state.weather, lambda: self.now)

    def tick(self, source=None):
        self.idle.tick(self.display, source, self.profile)

    def test_disabled_extras_are_skipped_without_losing_assignments(self):
        self.display['plants_enabled'] = False
        self.tick()
        self.assertEqual(self.idle.page(self.display), 4)
        self.now = 60
        self.tick()
        self.assertEqual(self.idle.page(self.display), 4)
        self.assertIn('watercan', self.display['modules'])
        self.display.update(plants_enabled=True, weather_enabled=False)
        self.idle = IdlePages(self.owner, self.owner.live_state.weather, lambda: self.now)
        self.tick()
        self.assertEqual(self.idle.page(self.display), 3)
        self.now = 120
        self.tick()
        self.assertEqual(self.idle.page(self.display), 3)
        self.assertEqual(self.display['idle_weather_entity'], 'weather.home')
        self.tick({'state': 'playing'})
        self.assertEqual(self.idle.page(self.display), 1)

    def test_idle_rotation_boundaries_and_immediate_resume(self):
        self.tick(); self.assertEqual(self.idle.page(self.display), 3)
        self.now = 29.99; self.tick(); self.assertEqual(self.idle.page(self.display), 3)
        self.now = 30; self.tick(); self.assertEqual(self.idle.page(self.display), 4)
        self.now = 60; self.tick(); self.assertEqual(self.idle.page(self.display), 3)
        self.now = 61; self.tick({'state': 'playing'})
        self.assertEqual(self.idle.page(self.display), 1)
        self.assertFalse(self.idle.view(self.display)['automatic'])

    def test_paused_eligible_media_and_outage_do_not_start_idle(self):
        self.tick({'state': 'paused'}); self.assertEqual(self.idle.page(self.display), 1)
        self.owner.stale = True; self.tick(); self.assertEqual(self.idle.page(self.display), 1)
        self.owner.stale = False; self.tick(); self.assertEqual(self.idle.page(self.display), 3)

    def test_separate_durations_and_navigation_reset(self):
        self.owner.config.update(watercan_display_seconds=12, weather_display_seconds=47)
        self.tick()
        self.now = 11.99; self.tick(); self.assertEqual(self.idle.page(self.display), 3)
        self.now = 12; self.tick(); self.assertEqual(self.idle.page(self.display), 4)
        self.now = 58.99; self.tick(); self.assertEqual(self.idle.page(self.display), 4)
        self.now = 59; self.tick(); self.assertEqual(self.idle.page(self.display), 3)
        self.now = 60; self.idle.event(self.display, 'hasp/panel/state/p3b63')
        self.assertEqual(self.idle.view(self.display)['deadline'], 107)
        self.now = 61; self.tick({'state': 'playing'})
        self.assertEqual(self.idle.page(self.display), 1)

    def test_overlay_holds_rotation_but_not_playback_resume(self):
        self.tick(); self.owner.overlay['One'] = True; self.now = 31
        self.tick(); self.assertEqual(self.idle.page(self.display), 3)
        self.tick({'state': 'playing'}); self.assertEqual(self.idle.page(self.display), 1)

    def test_always_visible_gear_is_reapplied_after_automatic_page_rotation(self):
        self.owner.config['display_menu'] = {'gear_visibility': 'always'}
        self.tick()
        self.owner.show_overlay.reset_mock()
        self.now = 30; self.tick()
        self.assertEqual(self.idle.page(self.display), 4)
        self.owner.show_overlay.assert_called_once_with(self.display, False, reset_timer=False)

    def test_independent_panels_and_manual_navigation(self):
        other = {**self.display, 'name': 'Two', 'id': 'two'}
        self.tick(); self.now = 20; self.idle.tick(other, None, self.profile)
        self.now = 30; self.tick(); self.idle.tick(other, None, self.profile)
        self.assertEqual(self.idle.page(self.display), 4); self.assertEqual(self.idle.page(other), 3)
        self.idle.event(self.display, 'hasp/panel/state/p4b63')
        self.assertEqual(self.idle.page(self.display), 3)
        self.assertEqual(self.idle.view(self.display)['deadline'], 60)

    def test_unconfigured_panel_and_manual_weather_with_media(self):
        disabled = {**self.display, 'name': 'Disabled', 'idle_weather_entity': '', 'modules': ['media']}
        self.idle.tick(disabled, None, self.profile); self.assertEqual(self.idle.page(disabled), 1)
        self.idle.event(self.display, 'hasp/panel/state/p3b63')
        self.tick({'state': 'playing'}); self.assertEqual(self.idle.page(self.display), 4)

    def test_manual_edges_wrap_skip_empty_media_and_return_after_destination_timer(self):
        self.owner.display_source.return_value = {'id': 'playing'}
        self.owner.overlay_mode = {}
        self.tick({'id': 'playing'})
        self.idle.navigate(self.display, -1, self.profile)
        self.assertEqual(self.idle.page(self.display), 4)
        self.now = 29.99; self.tick({'id': 'playing'})
        self.assertEqual(self.idle.page(self.display), 4)
        self.owner.overlay['One'] = True
        self.owner.overlay_mode['One'] = 'controls'
        self.now = 30; self.tick({'id': 'playing'})
        self.assertEqual(self.idle.page(self.display), 4)
        self.owner.overlay_mode['One'] = 'info'
        self.tick({'id': 'playing'})
        self.assertEqual(self.idle.page(self.display), 1)
        self.owner.display_source.return_value = None
        self.idle.navigate(self.display, 1, self.profile)
        self.assertEqual(self.idle.page(self.display), 3)
        self.idle.navigate(self.display, -1, self.profile)
        self.assertEqual(self.idle.page(self.display), 4)
        self.owner.display_source.return_value = {'id': 'resumed'}
        self.now = 31; self.tick({'id': 'resumed'})
        self.assertEqual(self.idle.page(self.display), 1)

    def test_edge_outside_open_menu_dismisses_without_navigation(self):
        self.owner.overlay['One'] = True
        self.owner.overlay_mode = {'One': 'controls'}
        self.idle.event(self.display, 'hasp/panel/state/p1b201')
        self.assertEqual(self.idle.page(self.display), 1)
        self.owner.show_overlay.assert_called_once_with(self.display, True, page=1, mode='info')

    def test_plants_only_idle_media_fallback_and_resume(self):
        self.display['idle_weather_entity'] = ''
        self.tick(); self.assertEqual(self.idle.page(self.display), 3)
        self.now = 60; self.tick(); self.assertEqual(self.idle.page(self.display), 3)
        self.owner.display_source.return_value = None
        self.idle.event(self.display, 'hasp/panel/state/p3b60')
        self.assertEqual(self.idle.page(self.display), 3)
        self.tick({'state': 'playing'}); self.assertEqual(self.idle.page(self.display), 1)

    def test_media_button_without_playback_keeps_plants_instead_of_empty_media(self):
        self.tick(); self.owner.display_source.return_value = None
        self.idle.event(self.display, 'hasp/panel/state/p3b60')
        self.assertEqual(self.idle.page(self.display), 3)
        self.owner.render.assert_not_called()

    def test_weather_menu_expiry_keeps_weather_page(self):
        self.tick(); self.now = 30; self.tick()
        owner = DisplayService.__new__(DisplayService)
        owner.idle_pages = self.idle; owner.watercan_panel = self.owner.watercan_panel
        owner.overlay_values = {}; owner.overlay = {}; owner.storage_errors = {}; owner.display_playback = {}
        owner.config = {'overlay_seconds': 10}; owner.command = Mock(); owner.overlay_deadline = {}
        owner._show_overlay(self.display, False)
        import json
        updates = [update for call in owner.command.call_args_list
                   for update in json.loads(call.args[2])]
        self.assertIn('page 4', updates)
        self.assertTrue(all(u['hidden'] for u in updates if isinstance(u, dict) and u['page'] == 4))


class IdleSettingsTests(unittest.TestCase):
    def test_save_reload_and_reject_invalid_combinations(self):
        with tempfile.TemporaryDirectory() as root:
            store = legacy_store(root)
            store.update_from_public({'display': {'modules': ['media', 'watercan'], 'idle_weather_entity': 'weather.home'}})
            self.assertEqual(legacy_store(root).public()['display']['idle_weather_entity'], 'weather.home')
            store.update_from_public({'display':{'modules':['media']}})
            for patch in [{'idle_weather_entity': 'sensor.home'}, {'idle_weather_entity': '../weather.home'}]:
                with self.assertRaises(ValueError): store.update_from_public({'display': patch})
            store.update_from_public({'display': {'idle_weather_entity': '', 'modules': ['media']}})
