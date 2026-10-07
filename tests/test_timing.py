import io
import json
import unittest
import tempfile
from contextlib import redirect_stdout
from unittest.mock import patch

from service.timing import measure, TimingLog, browser_records


class TimingTests(unittest.TestCase):
    def test_monotonic_seconds_and_failure_without_exception_details(self):
        for fail in (False, True):
            output = io.StringIO()
            with patch('service.timing.time.perf_counter', side_effect=[10, 12.25]), redirect_stdout(output):
                try:
                    with measure('poster.download_decode', source='video'):
                        if fail:
                            raise ValueError('private URL and token')
                except ValueError:
                    pass
            record = json.loads(output.getvalue().removeprefix('[timing] '))
            self.assertEqual(record, {'event': 'poster.download_decode', 'seconds': 2.25,
                                     'source': 'video', 'outcome': 'failed' if fail else 'ok'})
            self.assertNotIn('private', output.getvalue())

    def test_rotation_reopen_and_filter(self):
        with tempfile.TemporaryDirectory() as root:
            store = TimingLog(root)
            store.handler.maxBytes = 400
            for i in range(30):
                store.append({'event': 'poster.resolve' if i % 2 else 'plants.discovery_request', 'seconds': i})
            self.assertTrue(store.path.with_suffix('.jsonl.1').exists())
            store.close()
            reopened = TimingLog(root)
            try:
                self.assertEqual(reopened.recent(1)[0]['seconds'], 29)
                self.assertTrue(all(r['event'].startswith('poster') for r in reopened.recent(500, 'poster')))
                self.assertLess(len(reopened.recent(500)), 30)
                self.assertEqual(reopened.recent(1)[0]['origin'], 'service')
            finally:
                reopened.close()

    def test_legacy_thumbnail_cache_rows_are_hidden_without_deleting_history(self):
        with tempfile.TemporaryDirectory() as root:
            store = TimingLog(root)
            try:
                store.append({'event': 'plant.thumbnail_download_resize', 'seconds': 1, 'cached': False})
                store.append({'event': 'plant.thumbnail_download_resize', 'seconds': 0, 'cached': True})
                for category in ('all', 'plant'):
                    rows = store.recent(1, category)
                    self.assertEqual(len(rows), 1)
                    self.assertFalse(rows[0]['cached'])
                self.assertEqual(len(store.path.read_text().splitlines()), 2)
            finally:
                store.close()

    def test_browser_input_whitelist_and_durations(self):
        row = {'event': 'plants.browser_dom_render', 'seconds': 0.25, 'plants': 10,
               'url': 'private', 'token': 'private', 'display': 'forged'}
        self.assertEqual(browser_records({'records': [row]}),
                         [{'event': row['event'], 'seconds': 0.25, 'plants': 10}])
        for value in (True, -1, float('nan'), float('inf'), '1'):
            with self.assertRaises(ValueError):
                browser_records({'records': [{**row, 'seconds': value}]})
        with self.assertRaises(ValueError):
            browser_records({'records': [{**row, 'event': 'arbitrary'}]})
