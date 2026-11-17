from tests.fixtures import legacy_store
import io
import tempfile
import unittest
from unittest.mock import Mock, patch
from PIL import Image
from pathlib import Path
import requests
from service.app import DisplayService
from service.providers import _plex_metadata
from service.settings import SettingsStore

class ArtworkOrderTests(unittest.TestCase):
    def test_music_order_and_fallback_do_not_use_video_posters(self):
        for priority, order in [('album_first', ['Plex album', 'Plex track']),
                                ('track_first', ['Plex track', 'Plex album'])]:
            with self.subTest(priority=priority):
                worker = DisplayService.__new__(DisplayService)
                worker.artwork_image_cache = {}; worker.artwork_failures = {}
                source = {'id': 'music', 'media_type': 'music', 'title': 'Song',
                          'plex_album_image': '/album', 'plex_track_image': '/track',
                          'tmdb_image': 'https://image.test/poster', 'ha_image': '/ha'}
                source['image_candidates'] = worker.artwork_candidates(source, {
                    'entity': 'media_player.plex', 'music_artwork_priority': priority})
                self.assertEqual([c['provider'] for c in source['image_candidates']],
                                 order + ['Home Assistant'])
                worker.fetch_image = Mock(side_effect=[requests.ConnectionError(),
                    OSError('invalid image'), Image.new('RGB', (20, 30))])
                self.assertEqual(worker.resolve_artwork(source)['artwork_provider'], 'Home Assistant')
                self.assertEqual(worker.fetch_image.call_count, 3)
        for entity, expected in [('media_player.sonos', 'Home Assistant'),
                                 ('media_player.spotify', 'Spotify via Home Assistant')]:
            with self.subTest(entity=entity):
                candidates = worker.artwork_candidates(source, {'entity': entity})
                self.assertEqual([c['provider'] for c in candidates], [expected])

    def test_failed_preferred_provider_retries_after_cooldown_and_clears_public_link(self):
        worker = DisplayService.__new__(DisplayService)
        worker.artwork_image_cache = {}; worker.artwork_failures = {}
        source = {'id': 'video', 'title': 'Film', 'media_type': 'movie',
                  'tmdb_image': 'https://image.test/poster', 'plex_image': '/plex'}
        source['image_candidates'] = worker.artwork_candidates(source, {})
        worker.fetch_image = Mock(side_effect=[requests.ConnectionError(),
            Image.new('RGB', (20, 30)), Image.new('RGB', (20, 30))])
        with patch('service.app.time.monotonic', return_value=100):
            self.assertEqual(worker.resolve_artwork(source)['artwork_provider'], 'Plex')
        with patch('service.app.time.monotonic', return_value=129):
            self.assertEqual(worker.resolve_artwork(source)['artwork_provider'], 'Plex')
            self.assertEqual(worker.fetch_image.call_count, 2)
        with patch('service.app.time.monotonic', return_value=130):
            self.assertEqual(worker.resolve_artwork(source)['artwork_provider'], 'TMDB')
            self.assertEqual(source['artwork_public_url'], source['tmdb_image'])
        self.assertFalse(worker.artwork_failures)
        source['image_candidates'] = worker.artwork_candidates(source, {'artwork_priority': 'plex_first'})
        worker.fetch_image.return_value = Image.new('RGB', (20, 30))
        worker.fetch_image.side_effect = None
        self.assertEqual(worker.resolve_artwork(source)['artwork_provider'], 'Plex')
        self.assertNotIn('artwork_public_url', source)

    def test_same_artwork_restored_after_source_becomes_inactive(self):
        from service.state import LiveState
        worker=DisplayService.__new__(DisplayService)
        worker.live_state=LiveState();worker.live_artwork_keys={}
        source={'id':'plex-htpc','_artwork_key':'unchanged',
                '_artwork_image':Image.new('RGB',(20,30),'red')}
        worker.cache_live_artwork(source);worker.live_state.update([source])
        original=worker.live_state.image(source['id'])
        self.assertIsNotNone(original)
        worker.live_state.update([])
        self.assertIsNone(worker.live_state.image(source['id']))
        worker.cache_live_artwork(source);worker.live_state.update([source])
        self.assertEqual(worker.live_state.image(source['id']),original)
        self.assertTrue(worker.live_state.snapshot()['sources'][0]['artwork_version'])

    def test_tmdb_failure_falls_back_to_ha_and_recovers_after_cooldown(self):
        for failure in (requests.ConnectionError('download failed'), OSError('invalid image')):
            with self.subTest(failure=type(failure).__name__):
                worker = DisplayService.__new__(DisplayService)
                worker.artwork_image_cache = {}; worker.artwork_failures = {}
                source = {'id': 'prime', 'title': 'The Boys', 'media_type': 'tv',
                          'tmdb_image': 'https://image.test/poster', 'ha_image': '/ha'}
                source['image_candidates'] = worker.artwork_candidates(source, {})
                worker.fetch_image = Mock(side_effect=[failure, Image.new('RGB', (16, 9)),
                                                       Image.new('RGB', (2, 3))])
                with patch('service.app.time.monotonic', return_value=100):
                    first = worker.resolve_artwork(dict(source))
                self.assertEqual(first['artwork_provider'], 'Home Assistant')
                self.assertNotIn('artwork_public_url', first)
                with patch('service.app.time.monotonic', return_value=129):
                    cached = worker.resolve_artwork(dict(source))
                self.assertEqual(cached['artwork_provider'], 'Home Assistant')
                self.assertTrue(cached['_timing_cache_hit'])
                self.assertEqual(worker.fetch_image.call_count, 2)
                with patch('service.app.time.monotonic', return_value=130):
                    recovered = worker.resolve_artwork(dict(source))
                self.assertEqual(recovered['artwork_provider'], 'TMDB')
                self.assertEqual(recovered['artwork_public_url'], source['tmdb_image'])
                self.assertEqual(worker.fetch_image.call_count, 3)

    def test_all_failed_providers_show_card_and_recover_to_tmdb(self):
        worker = DisplayService.__new__(DisplayService)
        worker.artwork_image_cache = {}; worker.artwork_failures = {}
        source = {'id': 'prime', 'title': 'The Boys', 'artist': 'Season 5, Episode 7',
                  'media_type': 'tv', 'source_name': 'Prime Video',
                  'tmdb_image': 'https://image.test/poster', 'ha_image': '/ha',
                  'artwork_public_url': 'https://image.test/old-poster'}
        source['image_candidates'] = worker.artwork_candidates(source, {})
        worker.fetch_image = Mock(side_effect=requests.ConnectionError())
        with patch('service.app.time.monotonic', return_value=100):
            first = worker.resolve_artwork(dict(source))
        self.assertEqual(first['artwork_provider'], 'Playback information (no artwork)')
        self.assertNotIn('artwork_public_url', first)
        with patch('service.app.time.monotonic', return_value=129):
            cached = worker.resolve_artwork(dict(source))
        self.assertTrue(cached['_timing_cache_hit'])
        self.assertEqual(worker.fetch_image.call_count, 2)
        worker.fetch_image.side_effect = None
        worker.fetch_image.return_value = Image.new('RGB', (2, 3))
        with patch('service.app.time.monotonic', return_value=130):
            recovered = worker.resolve_artwork(dict(source))
        self.assertEqual(recovered['artwork_provider'], 'TMDB')
        self.assertFalse(recovered['_timing_cache_hit'])
        self.assertEqual(worker.fetch_image.call_count, 3)

    def test_video_posters(self):
        self.assertEqual(_plex_metadata({'type':'movie','thumb':'/movie'})['plex_image'],'/movie')
        self.assertEqual(_plex_metadata({'type':'episode','thumb':'/episode','grandparentThumb':'/series'})['plex_image'],'/series')
        self.assertNotIn('plex_image',_plex_metadata({'type':'episode','thumb':'/episode'}))

    def test_orders_missing_download_and_decode_fallback(self):
        encoded=io.BytesIO(); Image.new('RGB',(20,30),'red').save(encoded,format='PNG')
        for priority, order in [('tmdb_first',['TMDB','Plex','Home Assistant']),('plex_first',['Plex','TMDB','Home Assistant'])]:
            for failure in ('none','missing','download','decode','both','all'):
                with self.subTest(priority=priority,failure=failure):
                    obj=DisplayService.__new__(DisplayService)
                    obj.artwork_image_cache={}; obj.artwork_failures={}
                    obj.config={'providers':{'plex':{'server_url':'http://plex.test','token':'private'}}}
                    obj.ha={'url':'http://ha.test'}; obj.token='ha-private'; obj.session=Mock()
                    source={'id':'video','title':'Example','media_type':'movie','plex_image':'/plex','tmdb_image':'https://image.test/tmdb','ha_image':'/ha'}
                    if failure=='missing': source.pop('tmdb_image' if priority=='tmdb_first' else 'plex_image')
                    source['image_candidates']=obj.artwork_candidates(source,{'artwork_priority':priority})
                    self.assertEqual([c['provider'] for c in source['image_candidates']],order[1:] if failure=='missing' else order)
                    calls=[]
                    def get(url,**kwargs):
                        provider='Plex' if 'plex.test' in url else 'TMDB' if 'image.test' in url else 'Home Assistant'
                        calls.append(provider)
                        failed=provider==order[0] and failure in ('download','decode') or failure=='both' and provider in order[:2] or failure=='all'
                        if failed and failure!='decode': raise requests.ConnectionError('failed')
                        response=Mock(); response.content=b'not an image' if failed else encoded.getvalue(); return response
                    obj.session.get.side_effect=get
                    resolved=obj.resolve_artwork(source)
                    expected='Playback information (no artwork)' if failure=='all' else order[2] if failure=='both' else order[1] if failure in ('missing','download','decode') else order[0]
                    self.assertEqual(resolved['artwork_provider'] if resolved else None,expected)
                    self.assertEqual(calls,order if failure in ('both','all') else order[1:2] if failure=='missing' else order[:2] if failure in ('download','decode') else order[:1])
                    if resolved and expected=='Plex': self.assertNotIn('artwork_public_url',resolved)

    def test_per_source_override_preserves_other_source_and_default(self):
        with tempfile.TemporaryDirectory() as root:
            store=legacy_store(root)
            value=store.snapshot(); value['media']['sources'].append({'id':'second','entity':'media_player.second','label':'Second'})
            store.save(value)
            store.update_from_public({'source_id':'second','source':{'artwork_priority':'plex_first'}})
            sources=store.public()['sources']
            self.assertEqual([s['video']['artwork_priority'] for s in sources],['tmdb_first','plex_first'])
            with self.assertRaises(ValueError): store.update_from_public({'source_id':'absent','source':{'artwork_priority':'plex_first'}})

if __name__=='__main__': unittest.main()
