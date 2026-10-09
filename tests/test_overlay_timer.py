import json
import queue
import threading
import unittest
from unittest.mock import Mock, patch

from service.app import DisplayService, make_pages


class OverlayTimerTests(unittest.TestCase):
    def test_edge_only_accepts_short_click_once(self):
        worker, display = self.worker()
        for event in ('down', 'long', 'hold', 'lost', 'release'):
            message = Mock(topic='hasp/test/state/p1b201', payload=json.dumps({'event': event}).encode())
            worker.on_message(None, None, message)
        self.assertTrue(worker.events.empty())
        worker.on_message(None, None, Mock(topic='hasp/test/state/p1b201', payload=b'{"event":"up"}'))
        self.assertEqual(worker.events.get_nowait()[0], 'hasp/test/state/p1b201')
        self.assertTrue(worker.events.empty())

    def worker(self):
        worker = DisplayService.__new__(DisplayService)
        worker.config = {'overlay_seconds': 10, 'displays': [{'name': 'panel', 'node': 'test'}]}
        worker.panels = worker.config['displays']
        worker.overlay = {}
        worker.overlay_values = {'panel': {10: 'Title', 11: 'Artist'}}
        worker.overlay_deadline = {}
        worker.overlay_lock = threading.RLock()
        worker.storage_errors = {}
        worker.auto = True
        worker.command = Mock()
        worker.events = queue.Queue()
        worker.menu_requests = queue.Queue(maxsize=32)
        return worker, worker.config['displays'][0]

    def hidden(self, worker):
        return {value['id']: value['hidden'] for call in worker.command.call_args_list
                if call.args[1] == 'json'
                for value in json.loads(call.args[2]) if isinstance(value, dict) and 'hidden' in value}

    def pages(self, worker):
        return [value for call in worker.command.call_args_list if call.args[1] == 'json'
                for value in json.loads(call.args[2]) if isinstance(value, str)]

    def test_exact_deadline_and_media_refresh_cannot_extend_or_reopen_menu(self):
        worker, display = self.worker()
        with patch('service.app.time.monotonic', return_value=100):
            worker.show_overlay(display, True)
        self.assertEqual(worker.overlay_deadline['panel'], 110)
        with patch('service.app.time.monotonic', return_value=109.9):
            worker.show_overlay(display, True, reset_timer=False)
            worker.expire_overlays()
        self.assertTrue(worker.overlay['panel'])
        self.assertEqual(worker.overlay_deadline['panel'], 110)
        worker.command.reset_mock()
        with patch('service.app.time.monotonic', return_value=110):
            worker.expire_overlays()
        self.assertFalse(worker.overlay['panel'])
        self.assertTrue(all(self.hidden(worker)[i] for i in (10, 11, 12, 13, 14, 15, 16, 17)))
        self.assertIn('page 1', self.pages(worker))
        self.assertTrue(all(len(json.loads(call.args[2])) <= 4 for call in worker.command.call_args_list))
        worker.command.reset_mock()
        worker.show_overlay(display, True, reset_timer=False)
        worker.command.assert_not_called()

    def test_settings_menu_returns_to_artwork_and_new_touch_restarts_timer(self):
        worker, display = self.worker()
        with patch('service.app.time.monotonic', return_value=100):
            worker.show_overlay(display, True, page=2)
        self.assertIn('page 2', self.pages(worker))
        with patch('service.app.time.monotonic', return_value=105):
            worker.show_overlay(display, True)
        self.assertEqual(worker.overlay_deadline['panel'], 115)
        with patch('service.app.time.monotonic', return_value=115):
            worker.expire_overlays()
        self.assertIn('page 1', self.pages(worker))

    def test_idle_message_remains_after_menu_expiry(self):
        worker, display = self.worker()
        worker.shown = {'panel': None}
        worker.overlay_values = {'panel': {10: 'Nothing playing', 11: 'Waiting for an active media source'}}
        worker.show_overlay(display, True)
        worker.show_overlay(display, False)
        hidden = self.hidden(worker)
        self.assertFalse(hidden[10])
        self.assertFalse(hidden[11])
        self.assertTrue(all(hidden[i] for i in (9, 12, 13, 14, 15, 16, 17)))

    def test_outage_warning_remains_after_menu_expiry_without_rearming_it(self):
        worker, display = self.worker()
        worker.stale = True
        worker.shown = {'panel': ('source', 'Title')}
        with patch('service.app.time.monotonic', return_value=100):
            worker.show_overlay(display, True)
        with patch('service.app.time.monotonic', return_value=110):
            worker.expire_overlays()
        hidden = self.hidden(worker)
        self.assertFalse(hidden[10])
        self.assertFalse(hidden[11])
        self.assertTrue(all(hidden[i] for i in (9, 12, 13, 14)))
        self.assertEqual(worker.overlay_deadline['panel'], 110)
        self.assertFalse(worker.overlay['panel'])
        worker.stale = False
        worker.show_overlay(display, False)
        self.assertTrue(self.hidden(worker)[10])
        self.assertTrue(self.hidden(worker)[11])

    def test_sd_error_does_not_pin_buttons_and_failed_hide_is_retried(self):
        worker, display = self.worker()
        with patch('service.app.time.monotonic', return_value=100):
            worker.show_overlay(display, True)
        worker.storage_errors['panel'] = 'SD unavailable'
        worker.command.side_effect = RuntimeError('MQTT disconnected')
        with patch('service.app.time.monotonic', return_value=110):
            worker.expire_overlays()
        self.assertTrue(worker.overlay['panel'])
        worker.command.side_effect = None
        worker.command.reset_mock()
        with patch('service.app.time.monotonic', return_value=110):
            worker.expire_overlays()
        hidden = self.hidden(worker)
        self.assertFalse(hidden[10])
        self.assertFalse(hidden[11])
        self.assertTrue(all(hidden[i] for i in (12, 13, 14)))

    def test_independent_timer_hides_while_media_work_is_blocked(self):
        worker, display = self.worker()
        worker.overlay['panel'] = True
        worker.overlay_deadline['panel'] = 0
        hidden = threading.Event()
        original = worker._show_overlay
        def show(*args, **kwargs):
            original(*args, **kwargs)
            hidden.set()
        worker._show_overlay = show
        stop = threading.Event()
        timer = threading.Thread(target=worker.overlay_timer, args=(stop,))
        timer.start()
        try:
            # The media worker never runs here; only the timer can expire the overlay.
            self.assertTrue(hidden.wait(2))
            self.assertFalse(worker.overlay['panel'])
        finally:
            stop.set()
            timer.join(2)
        self.assertFalse(timer.is_alive())
        buttons = [item for item in make_pages(480, 800) if item['page'] == 1 and item['id'] in (12, 13, 14)]
        self.assertTrue(all(item['hidden'] for item in buttons))

    def test_unacknowledged_mqtt_command_is_not_assumed_delivered(self):
        worker = DisplayService.__new__(DisplayService)
        worker.client = Mock()
        worker.client.publish.return_value.is_published.return_value = False
        with self.assertRaisesRegex(RuntimeError, 'MQTT command timed out'):
            worker.command({'node': 'test'}, 'json', '[]')

    def test_shared_plant_menu_expires_without_leaving_watercan_or_rearming(self):
        from service.watercan_panel import WatercanPanel
        worker, display = self.worker()
        display['modules'] = ['media', 'watercan']
        worker.watercan_panel = WatercanPanel(worker, Mock())
        worker.watercan_panel.view(display).update(active=True, count=2)
        with patch('service.app.time.monotonic', return_value=100):
            worker.show_overlay(display, True, page=3)
        self.assertEqual(worker.overlay_deadline['panel'], 110)
        with patch('service.app.time.monotonic', return_value=111):
            worker.expire_overlays()
        updates = [update for call in worker.command.call_args_list
                   for update in json.loads(call.args[2])]
        hidden = {v['id']: v['hidden'] for v in updates if isinstance(v, dict) and v['page'] == 3}
        self.assertTrue(all(hidden[i] for i in (9, 60, 61, 62, 63, 64)))
        self.assertIn('page 3', updates)
        worker.command.reset_mock()
        worker.show_overlay(display, True, reset_timer=False)
        worker.command.assert_not_called()
        with patch('service.app.time.monotonic', return_value=120):
            self.assertTrue(worker.watercan_panel.event(display, 'hasp/test/state/p3b10'))
        self.assertEqual(worker.overlay_deadline['panel'], 130)
        self.assertTrue(worker.overlay['panel'])

    def test_shared_menu_fits_both_profiles_and_starts_hidden(self):
        from service.native_menu import menu_objects
        for width, height in ((480, 800), (800, 480)):
            for page in (1, 3):
                menu = menu_objects(page, width, height, watercan=True)
                self.assertTrue(all(v['hidden'] for v in menu if v['id'] < 200))
                edges = [v for v in menu if v['id'] in (200, 201)]
                self.assertEqual(len(edges), 2)
                self.assertTrue(all(not v['hidden'] and v['bg_opa'] == 0 for v in edges))
                buttons = [v for v in menu if v['obj'] == 'btn' and v['id'] not in (6, 7)]
                self.assertEqual(len(buttons), 5)
                self.assertEqual({v['x'] for v in buttons}, {12})
                self.assertTrue(all(v['x']+v['w'] < width/2 for v in buttons))
                for v in buttons:
                    self.assertLessEqual(v['x'] + v['w'], width)
                    self.assertLessEqual(v['y'] + v['h'], height)
                for a in buttons:
                    for b in buttons:
                        if a is b:
                            continue
                        self.assertFalse(a['x'] < b['x'] + b['w'] and b['x'] < a['x'] + a['w']
                                         and a['y'] < b['y'] + b['h'] and b['y'] < a['y'] + a['h'])

    def test_three_page_menu_uses_bounded_batches_and_retries_partial_hide(self):
        worker, display = self.worker()
        display.update(modules=['media', 'watercan'], idle_weather_entity='weather.home')
        worker.show_overlay(display, True)
        batches = [json.loads(call.args[2]) for call in worker.command.call_args_list]
        self.assertTrue(all(len(batch) <= 4 for batch in batches))
        self.assertEqual({u['page'] for batch in batches for u in batch if isinstance(u, dict)}, {1})
        self.assertTrue(any(u.get('id') == 12 for u in batches[0]))
        worker.command.reset_mock()
        worker.command.side_effect = [None, RuntimeError('MQTT disconnected')]
        with patch('service.app.time.monotonic', return_value=worker.overlay_deadline['panel']):
            worker.expire_overlays()
        self.assertTrue(worker.overlay['panel'])
        worker.command.reset_mock(); worker.command.side_effect = None
        with patch('service.app.time.monotonic', return_value=worker.overlay_deadline['panel']):
            worker.expire_overlays()
        self.assertFalse(worker.overlay['panel'])
        batches = [json.loads(call.args[2]) for call in worker.command.call_args_list]
        self.assertTrue(all(len(batch) <= 4 for batch in batches))
        self.assertTrue(all(u['hidden'] for batch in batches for u in batch if isinstance(u, dict)))
        self.assertEqual({u['page'] for batch in batches for u in batch if isinstance(u, dict)}, {1, 3, 4})
        self.assertIn('page 1', self.pages(worker))

    def test_reveal_failure_still_arms_expiry_and_bounds_command_waits(self):
        worker, display = self.worker()
        worker.command.side_effect = [None, RuntimeError('MQTT disconnected')]
        with patch('service.app.time.monotonic', return_value=100):
            with self.assertRaises(RuntimeError):
                worker.show_overlay(display, True)
        self.assertTrue(worker.overlay['panel'])
        self.assertEqual(worker.overlay_deadline['panel'], 110)
        self.assertTrue(all(call.kwargs['timeout'] is None for call in worker.command.call_args_list))
        worker.command.side_effect = None
        with patch('service.app.time.monotonic', return_value=110):
            worker.expire_overlays()
        self.assertFalse(worker.overlay['panel'])

    def test_entire_menu_transaction_has_two_second_deadline(self):
        worker, display = self.worker()
        with patch('service.app.time.monotonic', side_effect=[100, 100, 101.5, 102.1]):
            with self.assertRaisesRegex(RuntimeError, 'deadline exceeded'):
                worker.show_overlay(display, True)
        self.assertEqual(worker.command.call_count, 3)
        self.assertEqual(worker.command.return_value.wait_for_publish.call_args.kwargs['timeout'], .5)
        self.assertEqual(worker.overlay_deadline['panel'], 110)

    def test_menu_batches_are_queued_in_order_before_acknowledgement_waits(self):
        worker, display = self.worker(); worker.client = Mock()
        worker.command = DisplayService.command.__get__(worker)
        trace = []
        def publish(*args, **kwargs):
            trace.append('publish'); result = Mock()
            result.wait_for_publish.side_effect = lambda **kwargs: trace.append('wait')
            return result
        worker.client.publish.side_effect = publish
        worker.show_overlay(display, True)
        self.assertEqual(trace, ['publish']*3 + ['wait']*3)
        worker.client.publish.side_effect = None
        worker.client.publish.return_value.is_published.return_value = False
        with self.assertRaisesRegex(RuntimeError, 'menu command timed out'):
            worker.show_overlay(display, False)
        self.assertTrue(worker.overlay['panel'])

    def test_only_menu_reveals_and_settings_use_fast_queue(self):
        worker, display = self.worker()
        display.update(modules=['media', 'watercan'], idle_weather_entity='weather.home')
        for button, page in [('p1b1', 1), ('p1b14', 2), ('p3b10', 3), ('p3b64', 2), ('p4b3', 4), ('p4b64', 2), ('p2b23', 'back')]:
            worker.on_message(None, None, Mock(topic='hasp/test/state/'+button, payload=b'{"event":"up"}'))
            self.assertEqual(worker.menu_requests.get_nowait(), (display, page))
        for topic, payload in [('hasp/test/state/p1b12', b'{"event":"up"}'),
                               ('hasp/test/state/p3b63', b'{"event":"up"}'),
                               ('hasp/test/state/p1b1', b'{"event":"down"}'),
                               ('hasp/other/state/p1b1', b'{"event":"up"}'),
                               ('hasp/test/state/render_complete', b'{"outcome":"ready"}'),
                               ('hasp/test/state/p1b1', b'null')]:
            worker.on_message(None, None, Mock(topic=topic, payload=payload))
            self.assertEqual(worker.events.get_nowait(), (topic, payload.decode()))
        self.assertTrue(worker.menu_requests.empty())
        for _ in range(40):
            worker.on_message(None, None, Mock(topic='hasp/test/state/p1b1', payload=b'{"event":"up"}'))
        self.assertEqual(worker.menu_requests.qsize(), 32)
