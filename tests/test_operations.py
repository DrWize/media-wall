import unittest
from service.operations import Operations


class OperationTests(unittest.TestCase):
    def setUp(self):
        self.now = 100
        self.records = []
        self.ops = Operations(lambda: self.now, self.records.append)
        self.displays = [{'id': 'a', 'name': 'A'}, {'id': 'b', 'name': 'B'},
                         {'id': 'other', 'name': 'Other', 'source_ids': ['other']}]

    def movie(self, signature='movie-one'):
        return self.ops.movie('movie', 'media_player.test', signature, self.displays)[0]

    def test_multiple_displays_stages_and_duplicate_ack(self):
        operation = self.movie()
        self.now += 2; self.ops.ready(operation, True)
        self.now += 3; self.ops.selected(operation, 'panel:a')
        self.now += 1; self.ops.submitted(operation, 'panel:a', hits=1)
        self.now += 0.25
        self.assertTrue(self.ops.finish(operation, 'panel:a', 'ready'))
        self.assertFalse(self.ops.finish(operation, 'panel:a', 'ready'))
        record = self.records[0]
        self.assertEqual(record['seconds'], 6.25)
        self.assertEqual(record['preparation_seconds'], 2)
        self.assertEqual(record['selection_wait_seconds'], 3)
        self.assertEqual(record['render_report_seconds'], 1.25)
        self.assertEqual(record['cache_hits'], 2)
        self.assertTrue(self.ops.awaiting_submission(operation, 'panel:b'))
        self.assertFalse(self.ops.finish(operation, 'panel:other', 'ready'))

    def test_playback_identity_independent_of_cache_and_supersession(self):
        old = self.movie()
        self.assertEqual(self.movie(), old)
        new = self.movie('movie-two-same-poster')
        self.assertNotEqual(old, new)
        self.assertEqual([r['outcome'] for r in self.records], ['cancelled', 'cancelled'])
        self.assertFalse(self.ops.finish(old, 'panel:a', 'ready'))
        self.ops.inactive('movie', 'media_player.test')
        self.assertNotEqual(self.movie('movie-two-same-poster'), new)

    def test_timeout_is_not_success_and_restart_cancels(self):
        operation = self.movie()
        self.assertFalse(self.ops.finish({'id': operation}, 'panel:a', 'ready'))
        self.now += 30; self.ops.expire()
        self.assertTrue(all(r['outcome'] == 'timed_out' for r in self.records))
        self.assertFalse(self.ops.finish(operation, 'panel:a', 'ready'))
        self.now += 1; self.movie('next'); self.ops.cancel_pending()
        self.assertEqual(self.records[-1]['outcome'], 'cancelled')

    def test_timeout_while_waiting_for_selection_is_not_render_time(self):
        operation = self.movie()
        self.now += 2; self.ops.ready(operation, False)
        self.now += 28; self.ops.expire()
        row = self.records[0]
        self.assertEqual(row['preparation_seconds'], 2)
        self.assertEqual(row['selection_wait_seconds'], 28)
        self.assertEqual(row['render_report_seconds'], 0)

    def test_page_ownership_replay_degraded_and_browser_clock(self):
        operation = 'a' * 32
        self.assertEqual(self.ops.page('browser:test', 'client', 'Test', 'browser', operation), operation)
        self.assertEqual(self.ops.page('browser:test', 'client', 'Test', 'browser', operation), operation)
        self.assertIsNone(self.ops.page('browser:other', 'client', 'Other', 'browser', operation))
        self.now += 1
        self.assertFalse(self.ops.finish(operation, 'browser:other:client', 'ready'))
        self.assertTrue(self.ops.finish(operation, 'browser:test:client', 'degraded', browser_seconds=1.25))
        self.assertEqual(self.records[-1]['seconds'], 1.25)
        self.assertEqual(self.records[-1]['outcome'], 'degraded')

    def test_browser_instances_have_independent_completions(self):
        operation = self.movie()
        for client in ('one', 'two'):
            self.ops.target(operation, 'browser:test:' + client, 'Test', 'browser')
            self.ops.selected(operation, 'browser:test:' + client)
        self.ops.finish(operation, 'browser:test:one', 'ready', 0.1)
        self.assertTrue(self.ops.finish(operation, 'browser:test:two', 'degraded', 0.2))

    def test_late_video_classification_retains_pre_provider_start(self):
        self.now += 4
        operation, new = self.ops.movie('movie', 'media_player.test', 'confirmed-video', self.displays, started=100)
        self.assertTrue(new)
        self.ops.ready(operation, True)
        self.ops.selected(operation, 'panel:a'); self.ops.submitted(operation, 'panel:a')
        self.now += 1; self.ops.finish(operation, 'panel:a', 'ready')
        self.assertEqual(self.records[-1]['preparation_seconds'], 4)
        self.assertEqual(self.records[-1]['seconds'], 5)

