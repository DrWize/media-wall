import queue
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock

import requests
from service.app import DisplayService
from service.media_worker import MediaWorker
from service.state import LiveState


class MediaWorkerTests(unittest.TestCase):
    def test_first_touch_and_settings_do_not_wait_for_panel_http_or_sd_render(self):
        panel = {'id': 'panel', 'name': 'Panel', 'node': 'test', 'url': 'http://panel.test',
                 'modules': ['media'], 'orientations': {'portrait': {'rotate': 1, 'width': 480, 'height': 800}}}
        config = {'poll_seconds': .1, 'displays': [panel], 'media': {'sources': []},
                  'home_assistant': {'url': 'http://ha.test', 'token': 'test'},
                  'mqtt': {'host': 'test', 'username': 'test', 'password': 'test'}}
        for blocked_stage in ('active_profile', 'render'):
            with self.subTest(stage=blocked_stage), tempfile.TemporaryDirectory() as root:
                worker = DisplayService(config, root)
                worker.client = None; worker.watercan_panel = None
                worker.command = Mock(); worker.poll_sources = lambda stop: []
                worker.orientation = {'Panel': 'portrait'}; worker.orientation_applied = {'panel'}
                worker.active_profile = Mock(return_value=('portrait', panel['orientations']['portrait']))
                worker.render = Mock()
                blocked = threading.Event(); release = threading.Event(); visible = threading.Event()
                def slow(*args):
                    blocked.set(); release.wait(3)
                    return ('portrait', panel['orientations']['portrait'])
                setattr(worker, blocked_stage, slow)
                worker.show_overlay = lambda *args, **kwargs: visible.set()
                stop = threading.Event(); thread = threading.Thread(target=worker.run, kwargs={'stop_event': stop})
                thread.start()
                try:
                    self.assertTrue(blocked.wait(1))
                    for button in ('p1b1', 'p1b14'):
                        visible.clear()
                        worker.on_message(None, None, Mock(topic='hasp/test/state/'+button, payload=b'{"event":"up"}'))
                        self.assertTrue(visible.wait(.5), 'Menu waited for panel work')
                    self.assertFalse(release.is_set())
                    self.assertTrue(worker.events.empty())
                finally:
                    stop.set(); release.set(); thread.join(3)
                    worker.session.close(); worker.media_session.close()
                self.assertFalse(thread.is_alive())

    def test_slow_poll_does_not_block_panel_touch_controls(self):
        worker = DisplayService.__new__(DisplayService)
        panel = {'id': 'panel', 'name': 'Panel', 'node': 'test', 'modules': ['media']}
        worker.config = {'poll_seconds': 3, 'displays': [panel]}
        worker.panels = [panel]; worker.client = None
        worker.controls = queue.Queue(); worker.events = queue.Queue()
        worker.panel_retry = {}; worker.orientation = {'Panel': 'portrait'}
        worker.orientation_applied = set(); worker.current_profiles = {}
        worker.stale = False; worker.last_ha_success = time.monotonic()
        worker.active_sources = []; worker.live_state = LiveState()
        worker.overlay_timer = Mock(); worker.active_profile = Mock(return_value=('portrait', {}))
        worker.render = Mock(); worker.deploy_layout = Mock()
        started = threading.Event(); release = threading.Event(); touched = threading.Event()
        def poll(stop):
            started.set(); release.wait(3)
            return []
        worker.poll_sources = poll
        worker.show_overlay = lambda *args, **kwargs: touched.set()
        stop = threading.Event()
        thread = threading.Thread(target=worker.run, kwargs={'stop_event': stop})
        thread.start()
        try:
            self.assertTrue(started.wait(1))
            worker.events.put(('hasp/test/state/p1b1', '{"event":"up"}'))
            self.assertTrue(touched.wait(1), 'Touch was blocked by media fetching')
            self.assertFalse(release.is_set())
        finally:
            stop.set(); release.set(); thread.join(3)
        self.assertFalse(thread.is_alive())

    def test_failed_poll_preserves_last_success_and_recovers(self):
        calls = 0
        recovery = threading.Event(); failed = threading.Event(); recovered = threading.Event()
        def poll(stop):
            nonlocal calls
            calls += 1
            if calls == 1:
                return [{'id': 'old'}]
            if calls == 2:
                failed.set(); raise requests.ConnectionError('temporary outage')
            if calls == 3:
                recovery.wait(2); recovered.set()
                return [{'id': 'new'}]
            stop.wait(2)
            return []
        media = MediaWorker(poll, .01); media.start()
        try:
            self.assertTrue(failed.wait(1))
            self.assertEqual(media.latest()[1], [{'id': 'old'}])
            recovery.set(); self.assertTrue(recovered.wait(1))
            self.assertEqual(media.results.get(timeout=1)[1], [{'id': 'new'}])
        finally:
            recovery.set(); media.close()

    def test_shutdown_discards_inflight_result(self):
        started = threading.Event(); release = threading.Event()
        def poll(stop):
            started.set(); release.wait(2); return [{'id': 'obsolete'}]
        media = MediaWorker(poll, 3); media.start()
        self.assertTrue(started.wait(1))
        media.stop.set(); release.set(); media.close()
        self.assertIsNone(media.latest())

    def test_latest_snapshot_queue_is_bounded(self):
        media = MediaWorker(lambda stop: [], 3)
        self.assertEqual(media.results.maxsize, 1)
        self.assertIsNone(media.latest())


if __name__ == '__main__': unittest.main()
