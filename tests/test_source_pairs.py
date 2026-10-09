from service.state import LiveState
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import requests
from service.app import DisplayService
from service.media import select_source
from service.settings import SettingsStore, default_settings, validate_settings


class SourcePairTests(unittest.TestCase):
    def legacy(self):
        settings = default_settings()
        settings['media']['sources'] = [
            {'id': 'sonos-arc', 'label': 'Sonos Arc', 'entity': 'media_player.arc', 'kind': 'sonos',
             'music_artwork_priority': 'track_first'},
            {'id': 'apple-tv', 'label': 'Apple TV', 'entity': 'media_player.tv', 'artwork_priority': 'plex_first'},
            {'id': 'plex-htpc', 'label': 'HTPC', 'entity': 'media_player.htpc', 'artwork_priority': 'tmdb_first'}]
        return settings

    def test_migration_backed_up_persistent_idempotent_and_preserves_preferences(self):
        old = self.legacy()
        with tempfile.TemporaryDirectory() as root:
            Path(root, 'settings.json').write_text(json.dumps(old))
            store = SettingsStore(root)
            new = store.snapshot()
            self.assertEqual(new['schema'], 2)
            pair, htpc = new['media']['sources']
            self.assertEqual((pair['id'], pair['label']), ('living-room', 'Living room'))
            self.assertEqual(pair['music']['entity'], 'media_player.arc')
            self.assertEqual(pair['music']['music_artwork_priority'], 'track_first')
            self.assertEqual(pair['video']['artwork_priority'], 'plex_first')
            self.assertEqual(htpc['video']['entity'], 'media_player.htpc')
            self.assertIsNone(htpc['music'])
            self.assertEqual(new['displays'][0]['name'], 'Living room display')
            for key in ('node', 'url'):
                self.assertEqual(new['displays'][0][key], old['displays'][0][key])
            backups = list(Path(root, 'backups').glob('settings-*.json'))
            self.assertEqual(json.loads(backups[0].read_text()), old)
            self.assertEqual(SettingsStore(root).snapshot(), new)
            self.assertEqual(len(list(Path(root, 'backups').glob('settings-*.json'))), 1)

    def test_pair_crud_validation_and_failed_save_keeps_previous(self):
        with tempfile.TemporaryDirectory() as root:
            store = SettingsStore(root)
            sources = store.public()['sources']
            sources.append({'id': 'music-only', 'label': 'Kitchen', 'music': {'entity': 'media_player.kitchen'}})
            store.update_from_public({'sources': sources})
            sources = store.public()['sources']
            sources[1]['video'] = {'entity': 'media_player.kitchen_tv', 'artwork_priority': 'plex_first'}
            store.update_from_public({'sources': sources})
            stable = store.snapshot()
            for invalid in ([], [{'id': 'empty', 'music': None, 'video': None}],
                            [sources[0], sources[0]],
                            [{'id': 'bad', 'music': {'entity': 'light.kitchen'}}]):
                with self.assertRaises(ValueError):
                    store.update_from_public({'sources': invalid})
                self.assertEqual(store.snapshot(), stable)
            store.update_from_public({'sources': [sources[1]]})
            self.assertEqual(store.public()['sources'][0]['label'], 'Kitchen')

    def worker(self, states):
        worker = DisplayService.__new__(DisplayService)
        worker.live_state = LiveState(); worker.panels = []
        worker.ha = {'url': 'http://ha.test'}
        worker.token = 'test-only'
        worker.session = Mock()
        worker.pause_started = {}
        def get(url, **kwargs):
            value = states[url.rsplit('/', 1)[-1]]
            if isinstance(value, Exception):
                raise value
            response = Mock()
            response.json.return_value = value
            return response
        worker.session.get.side_effect = get
        return worker

    def state(self, state, media_type):
        return {'state': state, 'attributes': {'media_title': media_type, 'media_content_type': media_type,
                                               'entity_picture': '/cover'}}

    def test_video_priority_music_fallback_inactive_slots_and_rotation(self):
        pair = validate_settings(self.legacy())['media']['sources'][0]
        states = {'media_player.tv': self.state('playing', 'movie'),
                  'media_player.arc': self.state('playing', 'music')}
        worker = self.worker(states)
        active = worker.fetch_source(pair)
        self.assertEqual((active['id'], active['slot'], active['media_type']), ('living-room', 'video', 'movie'))
        self.assertEqual(worker.session.get.call_count, 1)
        for video_state in ('idle', 'unavailable', 'off'):
            states['media_player.tv']['state'] = video_state
            self.assertEqual(worker.fetch_source(pair)['slot'], 'music')
        states['media_player.tv'] = requests.ConnectionError('offline')
        self.assertEqual(worker.fetch_source(pair)['slot'], 'music')
        states['media_player.tv'] = self.state('paused', 'movie')
        self.assertEqual(worker.fetch_source(pair)['slot'], 'video')
        states['media_player.tv']['state'] = 'idle'
        states['media_player.arc']['state'] = 'idle'
        self.assertIsNone(worker.fetch_source(pair))
        states['media_player.arc']['state'] = 'playing'
        states['media_player.arc']['attributes']['source'] = 'TV'
        self.assertIsNone(worker.fetch_source(pair))
        active_sources = [{'id': 'living-room'}, {'id': 'plex-htpc'}]
        self.assertEqual(select_source(active_sources, 'living-room', True)['id'], 'plex-htpc')
        self.assertEqual(select_source(active_sources, 'plex-htpc', True)['id'], 'living-room')

    def test_expired_video_pause_falls_back_to_music_then_idle(self):
        pair = validate_settings(self.legacy())['media']['sources'][0]
        states = {'media_player.tv': self.state('paused', 'movie'),
                  'media_player.arc': self.state('playing', 'music')}
        worker = self.worker(states)
        with patch('service.app.time.time', return_value=100):
            self.assertEqual(worker.fetch_source(pair)['slot'], 'video')
        with patch('service.app.time.time', return_value=399):
            self.assertEqual(worker.fetch_source(pair)['slot'], 'video')
        with patch('service.app.time.time', return_value=400):
            fallback = worker.fetch_source(pair)
            self.assertEqual(fallback['slot'], 'music')
            self.assertEqual(select_source([fallback], pair['id'], True), fallback)
            states['media_player.arc']['state'] = 'idle'
            self.assertIsNone(worker.fetch_source(pair))
            self.assertIsNone(select_source([], pair['id'], True))
            states['media_player.tv']['state'] = 'playing'
            self.assertEqual(worker.fetch_source(pair)['slot'], 'video')

    def test_pair_artwork_uses_slot_preferences_and_existing_provider_fallback(self):
        pair = validate_settings(self.legacy())['media']['sources'][0]
        states = {'media_player.tv': self.state('playing', 'movie'),
                  'media_player.arc': self.state('playing', 'music')}
        worker = self.worker(states)
        worker.enricher = Mock()
        worker.enricher.enrich.side_effect = lambda value: {**value, 'plex_image': '/plex', 'tmdb_image': '/tmdb'}
        active = worker.fetch_source(pair)
        self.assertEqual([c['provider'] for c in active['image_candidates']], ['Plex', 'TMDB', 'Home Assistant'])
        pair['video']['artwork_priority'] = 'tmdb_first'
        active = worker.fetch_source(pair)
        self.assertEqual([c['provider'] for c in active['image_candidates']], ['TMDB', 'Plex', 'Home Assistant'])
