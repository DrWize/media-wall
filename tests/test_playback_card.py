import unittest
from unittest.mock import Mock, patch

import requests

from PIL import Image

from service.app import DisplayService
from service.state import LiveState


class PlaybackCardTests(unittest.TestCase):
    def worker(self):
        worker = DisplayService.__new__(DisplayService)
        worker.artwork_image_cache = {}
        worker.artwork_failures = {}
        worker.pause_started = {}
        worker.live_artwork_keys = {}
        worker.live_state = LiveState()
        worker.ha = {'url': 'http://ha.test'}
        worker.token = 'test-only'
        worker.session = Mock()
        worker.enricher = Mock()
        worker.config = {'media': {'sources': [{
            'id': 'living-room', 'label': 'Living room',
            'video': {'entity': 'media_player.living_room'}}]}}
        worker.panels = []
        worker.stale = False
        worker.session.get.return_value.json.return_value = {
            'state': 'playing', 'attributes': {
                'app_name': 'YouTube', 'app_id': 'com.google.ios.youtube',
                'media_title': 'Deep Chillout Music For Relaxation',
                'media_artist': 'Chillout Moonlight', 'media_duration': 3638,
                'media_position': 2}}
        return worker

    def test_youtube_without_artwork_stays_active_and_has_web_image(self):
        worker = self.worker()
        active = worker.poll_sources()
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]['source_name'], 'YouTube')
        self.assertEqual(active[0]['media_type'], 'video')
        worker.enricher.enrich.assert_not_called()
        worker.apply_sources(active, 100)
        snapshot = worker.live_state.snapshot()['sources'][0]
        self.assertEqual(snapshot['title'], 'Deep Chillout Music For Relaxation')
        self.assertEqual(snapshot['artist'], 'Chillout Moonlight')
        self.assertEqual(snapshot['artwork_provider'], 'Playback information (no artwork)')
        self.assertTrue(snapshot['artwork_version'])
        self.assertIsNotNone(worker.live_state.image('living-room', (480, 800)))
        self.assertEqual(worker.poll_sources()[0]['_artwork_key'], active[0]['_artwork_key'])

    def test_new_missing_title_replaces_old_poster_and_artwork_can_recover(self):
        worker = self.worker()
        source = {'id': 'living-room', 'title': 'New title', 'artist': 'Å Ä Ö',
                  'source_name': 'YouTube', 'image_candidates': []}
        worker.artwork_image_cache['living-room'] = ('old-poster', Image.new('RGB', (2, 3), 'red'))
        card = worker.resolve_artwork(dict(source))
        self.assertEqual(card['_artwork_image'].size, (640, 640))
        repeated = worker.resolve_artwork(dict(source))
        self.assertTrue(repeated['_timing_cache_hit'])
        changed = worker.resolve_artwork({**source, 'title': 'A different video'})
        self.assertNotEqual(card['_artwork_key'], changed['_artwork_key'])
        worker.fetch_image = Mock(return_value=Image.new('RGB', (16, 9), 'blue'))
        recovered = worker.resolve_artwork({**source, 'image_candidates': [
            {'url': '/new-image', 'transport': 'home_assistant', 'provider': 'Home Assistant'}]})
        self.assertEqual(recovered['artwork_provider'], 'Home Assistant')
        self.assertEqual(recovered['_artwork_image'].size, (16, 9))

    def test_missing_artwork_does_not_override_stopped_or_expired_pause(self):
        worker = self.worker()
        state = worker.session.get.return_value.json.return_value
        state['state'] = 'idle'
        self.assertEqual(worker.poll_sources(), [])
        state.update(state='paused', last_changed='2000-01-01T00:00:00+00:00')
        self.assertEqual(worker.poll_sources(), [])

    def test_failed_artwork_stays_active_replaces_old_poster_and_recovers(self):
        worker = self.worker()
        state = worker.session.get.return_value.json.return_value
        state['attributes']['entity_picture'] = '/broken-image'
        worker.artwork_image_cache['living-room'] = ('old-poster', Image.new('RGB', (2, 3), 'red'))
        worker.fetch_image = Mock(side_effect=requests.ConnectionError())
        with patch('service.app.time.monotonic', return_value=100):
            first = worker.poll_sources()
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0]['artwork_provider'], 'Playback information (no artwork)')
        self.assertEqual(first[0]['_artwork_image'].size, (640, 640))
        self.assertNotIn('artwork_public_url', first[0])
        with patch('service.app.time.monotonic', return_value=129):
            repeated = worker.poll_sources()
        self.assertTrue(repeated[0]['_timing_cache_hit'])
        self.assertEqual(worker.fetch_image.call_count, 1)
        state['attributes']['media_title'] = 'A different video'
        with patch('service.app.time.monotonic', return_value=129):
            changed = worker.poll_sources()
        self.assertNotEqual(changed[0]['_artwork_key'], first[0]['_artwork_key'])
        worker.fetch_image.side_effect = None
        worker.fetch_image.return_value = Image.new('RGB', (16, 9), 'blue')
        with patch('service.app.time.monotonic', return_value=160):
            recovered = worker.poll_sources()
        self.assertEqual(recovered[0]['artwork_provider'], 'Home Assistant')
        self.assertEqual(recovered[0]['_artwork_image'].size, (16, 9))
        state.update(state='paused', last_changed='2000-01-01T00:00:00+00:00')
        self.assertEqual(worker.poll_sources(), [])


if __name__ == '__main__':
    unittest.main()
