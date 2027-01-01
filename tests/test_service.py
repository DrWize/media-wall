from service.state import LiveState
import importlib.util
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('service_app', ROOT/'service/app.py')
service = importlib.util.module_from_spec(spec); spec.loader.exec_module(service)


class ServiceTests(unittest.TestCase):
    def test_removed_sonos_does_not_discard_other_room_artwork(self):
        obj = service.DisplayService.__new__(service.DisplayService)
        obj.live_state = LiveState()
        obj.panels = []
        obj.ha = {'url': 'http://ha.test'}
        obj.token = 'fixture'
        obj.session = Mock()
        obj.pause_started = {}
        obj.artwork_image_cache = {}
        obj.artwork_failures = {}
        obj.config = {'media': {'sources': [
            {'id': room, 'music': {'entity': 'media_player.' + room, 'kind': 'sonos'}}
            for room in ('missing', 'working')]}}
        missing = service.requests.Response()
        missing.status_code = 404
        playing = Mock()
        playing.json.return_value = {'state': 'playing', 'attributes': {
            'media_title': 'Fixture', 'media_artist': 'Artist', 'entity_picture': '/cover.jpg'}}
        obj.session.get.side_effect = [missing, playing]
        obj.fetch_image = Mock(return_value=Image.new('RGB', (8, 8), 'red'))
        active = obj.poll_sources()
        self.assertEqual([item['id'] for item in active], ['working'])
        self.assertEqual(active[0]['_artwork_image'].getpixel((0, 0)), (255, 0, 0))

    def test_sonos_music_cover_and_tv_exclusion(self):
        obj = service.DisplayService.__new__(service.DisplayService)
        obj.live_state = LiveState(); obj.panels = []
        obj.ha = {'url': 'http://ha.test'}
        obj.token = 'test-only'
        obj.session = Mock()
        obj.pause_started = {}
        source = {'id': 'arc', 'entity': 'media_player.arc', 'kind': 'sonos'}
        attributes = {'media_title': 'A Girl Like You', 'media_artist': 'Edwyn Collins',
                      'entity_picture': '/cover.jpg', 'source': 'Spotify'}
        obj.session.get.return_value.json.return_value = {'state': 'playing', 'attributes': attributes}
        result = obj.fetch_source(source)
        self.assertEqual(result['image'], '/cover.jpg')
        self.assertEqual(result['subtitle'], 'Edwyn Collins')
        for value in ('TV', ' tv ', 'Tv'):
            attributes['source'] = value
            self.assertIsNone(obj.fetch_source(source))
        # Exclusion belongs only to Sonos, not other sources named TV.
        self.assertIsNotNone(obj.fetch_source({**source, 'kind': 'tv'}))

    def test_artwork_is_contained_for_any_profile(self):
        image = service.fit_artwork(Image.new('RGB', (200, 300), 'red'), (800, 480))
        self.assertEqual(image.size, (800, 480))
        self.assertEqual(image.getpixel((239, 240)), (8, 9, 11))
        self.assertEqual(image.getpixel((400, 239)), (255, 0, 0))

    def test_black_swap_hides_draw_then_reveals_once(self):
        obj=service.DisplayService.__new__(service.DisplayService)
        calls=[]; obj.prop=lambda *args: calls.append(args)
        original=service.time.sleep; service.time.sleep=lambda seconds: calls.append(('sleep',seconds))
        display={'transition':{'mode':'black_swap','cover_ms':100,'settle_ms':850}}
        try:
            obj.transition_to(display,'L:/poster.png')
        finally:
            service.time.sleep=original
        self.assertEqual(calls, [(display,2,'hidden',False),('sleep',.1),(display,1,'src',''),(display,1,'src','L:/poster.png'),('sleep',.85),(display,2,'hidden',True)])

    def test_black_swap_reveals_panel_after_failed_image_command(self):
        obj=service.DisplayService.__new__(service.DisplayService)
        calls=[]
        def prop(display, object_id, key, value):
            calls.append((object_id,key,value))
            if object_id == 1:
                raise RuntimeError('simulated image failure')
        obj.prop=prop
        original=service.time.sleep; service.time.sleep=lambda seconds: None
        try:
            with self.assertRaises(RuntimeError):
                obj.transition_to({'transition':{'mode':'black_swap'}}, 'L:/poster.png')
        finally:
            service.time.sleep=original
        self.assertEqual(calls[-1], (2,'hidden',True))

    def test_panel_text_uses_font_safe_separators(self):
        self.assertEqual(service.panel_text('Series • S2 · E7'), 'Series - S2 - E7')

    def test_swedish_normalization_and_bounded_synopsis(self):
        self.assertEqual(service.panel_text('  A\u030aringa\n pa\u030a o\u0308n • Äldre ...  '), 'Åringa på ön - Äldre ...')
        obj = service.DisplayService.__new__(service.DisplayService)
        source = {'media_type': 'music', 'artist': 'Åsa', 'album': 'Över älven',
                  'overview': 'Åsa söker efter förändringen på ön. ' * 30}
        detail, overview, name, progress = obj.metadata_lines(source)
        self.assertEqual(detail, 'Åsa - Över älven')
        self.assertLessEqual(len(overview), 145)
        self.assertTrue(overview.endswith('...'))
        self.assertEqual((name, progress), ('', ''))
        self.assertEqual(obj.metadata_lines({'media_type': 'tv', 'season': None,
                          'episode': None, 'overview': None}), ('', '', '', ''))

    def test_metadata_boxes_fit_both_orientations_without_overlapping_menu(self):
        for width, height in ((480, 800), (800, 480)):
            objects = {x['id']: x for x in service.make_pages(width, height, watercan=True) if x['page'] == 1}
            ids = (10, 11, 17)
            for previous, current in zip(ids, ids[1:]):
                self.assertLessEqual(objects[previous]['y'] + objects[previous]['h'], objects[current]['y'])
            self.assertTrue(all(objects[i]['x'] >= objects[7]['x'] + objects[7]['w'] for i in ids))
            for object_id in ids:
                item = objects[object_id]
                self.assertLessEqual(item['x'] + item['w'], width)
                self.assertLessEqual(item['y'] + item['h'], height)

    def test_example_configuration_is_shareable(self):
        config = service.load_config(ROOT/'config/display-service.example.yaml')
        self.assertEqual(config['displays'][0]['orientations']['portrait']['width'], 480)
        self.assertEqual(config['displays'][0]['transition']['mode'], 'black_swap')
        self.assertEqual(config['mqtt']['password_env'], 'MQTT_PASSWORD')

    def test_required_environment_value(self):
        original = os.environ.pop('TEST_DISPLAY_SECRET', None)
        try:
            with self.assertRaises(RuntimeError):
                service.environment({'token_env':'TEST_DISPLAY_SECRET'}, 'token_env')
        finally:
            if original is not None:
                os.environ['TEST_DISPLAY_SECRET'] = original

    def test_panel_layout_and_metadata_include_rich_overlay(self):
        pages = service.make_pages(480, 800)
        self.assertTrue({10, 11, 15, 16, 17} <= {item['id'] for item in pages if item['page'] == 1})
        obj = service.DisplayService.__new__(service.DisplayService)
        obj.live_state = LiveState(); obj.panels = []
        detail, overview, source_name, progress = obj.metadata_lines({
            'media_type':'tv','season':2,'episode':7,'episode_title':'North','year':'2026',
            'overview':'Short synopsis','source_name':'Plex','position':65,'duration':3600})
        self.assertIn('S2 E7', detail)
        self.assertEqual(overview, 'Short synopsis')
        self.assertEqual(source_name, 'Plex')
        self.assertEqual(progress, '1:05 / 60:00')
        self.assertEqual(obj.metadata_lines({'state': 'paused', 'source_name': 'Plex'})[2], 'Plex - Paused')

    def test_timestamp_progress_pause_seek_and_resynchronization(self):
        obj = service.DisplayService.__new__(service.DisplayService)
        obj.live_state = LiveState(); obj.panels = []
        obj.ha = {'url': 'http://ha.test'}; obj.token = 'test-only'
        obj.session = Mock(); obj.pause_started = {}
        attributes = {'media_position': 60, 'media_duration': 120,
                      'media_position_updated_at': '1970-01-01T00:01:40Z'}
        state = {'state': 'playing', 'attributes': attributes}
        obj.session.get.return_value.json.return_value = state
        source = {'id': 'video', 'entity': 'media_player.video'}
        with unittest.mock.patch.object(service.time, 'time', return_value=110):
            playing = obj.fetch_player(source)
            self.assertEqual(playing['position'], 70)
            self.assertEqual(obj.metadata_lines(playing)[3], '1:10 / 2:00')
            state['state'] = 'paused'
            self.assertEqual(obj.fetch_player(source)['position'], 60)
            state['state'] = 'playing'
            attributes.update(media_position=10, media_position_updated_at='1970-01-01T00:01:48Z')
            self.assertEqual(obj.fetch_player(source)['position'], 12)
            attributes['media_position'] = 119
            self.assertEqual(obj.fetch_player(source)['position'], 120)
            # Metadata enrichment cannot undo HA progress; Plex is a fallback.
            obj.enricher = Mock()
            obj.enricher.enrich.side_effect = lambda value: {**value, 'position': 42}
            self.assertEqual(obj.fetch_player(source)['position'], 120)
            attributes.pop('media_position')
            self.assertEqual(obj.fetch_player(source)['position'], 42)

    def test_progress_missing_invalid_and_future_timestamps(self):
        resolve = service.playback_position
        for stamp in (None, 'bad', '1970-01-01T00:02:00Z', '1970-01-01T00:00:00'):
            self.assertEqual(resolve(20, 100, 'playing', stamp, now=110), 20)
        self.assertEqual(resolve(20, 100, 'playing', '1970-01-01T01:01:40+01:00', now=110), 30)
        self.assertEqual(resolve(-5, 100), 0)
        for invalid in (None, 'unknown', float('nan'), float('inf')):
            self.assertIsNone(resolve(invalid))
        obj = service.DisplayService.__new__(service.DisplayService)
        obj.live_state = LiveState(); obj.panels = []
        for source in ({'duration': 100}, {'position': 20}, {'position': 20, 'duration': 'unknown'},
                       {'position': 20, 'duration': float('inf')}):
            self.assertEqual(obj.metadata_lines(source)[3], '')

    def test_confirmed_pause_expires_and_playing_resets_grace(self):
        obj = service.DisplayService.__new__(service.DisplayService)
        obj.live_state = LiveState(); obj.panels = []
        obj.ha = {'url': 'http://ha.test'}
        obj.token = 'test-only'
        obj.session = Mock()
        obj.pause_started = {}
        obj.session.get.return_value.json.return_value = {
            'state': 'paused', 'attributes': {'media_title': 'Track', 'entity_picture': '/cover'}}
        source = {'id': 'music', 'entity': 'media_player.music', 'kind': 'music'}
        with unittest.mock.patch.object(service.time, 'time', return_value=100):
            self.assertIsNotNone(obj.fetch_player(source))
        with unittest.mock.patch.object(service.time, 'time', return_value=399.9):
            self.assertIsNotNone(obj.fetch_player(source))
        with unittest.mock.patch.object(service.time, 'time', return_value=400):
            self.assertIsNone(obj.fetch_player(source))
        obj.session.get.return_value.json.return_value['state'] = 'playing'
        self.assertIsNotNone(obj.fetch_player(source))
        obj.session.get.return_value.json.return_value['state'] = 'paused'
        with unittest.mock.patch.object(service.time, 'time', return_value=500):
            self.assertIsNotNone(obj.fetch_player(source))
        self.assertEqual(obj.pause_started[source['entity']], 500)
        obj.session.get.return_value.json.return_value['attributes']['media_title'] = 'New track'
        with unittest.mock.patch.object(service.time, 'time', return_value=800):
            self.assertIsNone(obj.fetch_player(source))
        self.assertEqual(obj.pause_started[source['entity']], 500)
        # Metadata, repeated polling and a temporary non-playing state cannot
        # rearm an expired pause. Only confirmed playback may do that.
        for state in ('paused', 'idle', 'paused', 'unavailable', 'paused'):
            obj.session.get.return_value.json.return_value['state'] = state
            with unittest.mock.patch.object(service.time, 'time', return_value=900):
                self.assertIsNone(obj.fetch_player(source))
        obj.session.get.return_value.json.return_value['state'] = 'playing'
        self.assertIsNotNone(obj.fetch_player(source))
        obj.session.get.return_value.json.return_value['state'] = 'paused'
        with unittest.mock.patch.object(service.time, 'time', return_value=1000):
            self.assertIsNotNone(obj.fetch_player(source))

    def test_pause_metadata_and_timestamp_changes_do_not_extend_grace(self):
        obj = service.DisplayService.__new__(service.DisplayService)
        obj.live_state = LiveState(); obj.panels = []
        obj.ha = {'url': 'http://ha.test'}
        obj.token = 'test-only'
        obj.session = Mock()
        obj.pause_started = {}
        state = {'state': 'paused', 'last_changed': '1970-01-01T00:01:40Z',
                 'attributes': {'media_title': 'Track', 'entity_picture': '/cover'}}
        obj.session.get.return_value.json.return_value = state
        source = {'id': 'music', 'entity': 'media_player.music'}
        with unittest.mock.patch.object(service.time, 'time', return_value=399):
            self.assertIsNotNone(obj.fetch_player(source))
        state['attributes'].update(media_title='Changed title', source='Changed source')
        state['last_changed'] = '1970-01-01T00:06:39Z'
        for now in (400, 700):
            with unittest.mock.patch.object(service.time, 'time', return_value=now):
                self.assertIsNone(obj.fetch_player(source))

    def test_pause_uses_ha_transition_time_after_restart(self):
        obj = service.DisplayService.__new__(service.DisplayService)
        obj.live_state = LiveState(); obj.panels = []
        obj.ha = {'url': 'http://ha.test'}
        obj.token = 'test-only'
        obj.session = Mock()
        obj.pause_started = {}
        obj.session.get.return_value.json.return_value = {
            'state': 'paused', 'last_changed': '1970-01-01T00:01:40Z',
            'attributes': {'media_title': 'Track', 'entity_picture': '/cover'}}
        with unittest.mock.patch.object(service.time, 'time', return_value=400):
            self.assertIsNone(obj.fetch_player({'id': 'music', 'entity': 'media_player.music'}))

    def test_failed_poll_retains_pause_then_recovery_applies_expiry(self):
        obj = service.DisplayService.__new__(service.DisplayService)
        obj.live_state = LiveState(); obj.panels = []
        obj.ha = {'url': 'http://ha.test'}
        obj.token = 'test-only'; obj.session = Mock(); obj.pause_started = {}
        obj.config = {'media': {'sources': [{'id': 'music', 'entity': 'media_player.music'}]}}
        obj.panels = [{'name': 'panel'}]; obj.shown = {}; obj.stale = False
        obj.live_state = service.LiveState(); obj.cache_live_artwork = Mock()
        obj.resolve_artwork = lambda source: source
        obj.session.get.return_value.json.return_value = {
            'state': 'paused', 'last_changed': '1970-01-01T00:01:40Z',
            'attributes': {'media_title': 'Track', 'entity_picture': '/cover'}}
        with unittest.mock.patch.object(service.time, 'time', return_value=399):
            obj.refresh_sources()
        self.assertEqual(obj.active_sources[0]['state'], 'paused')
        obj.session.get.side_effect = service.requests.ConnectionError('temporary outage')
        with unittest.mock.patch.object(service.time, 'time', return_value=400):
            with self.assertRaises(service.requests.ConnectionError):
                obj.refresh_sources()
        self.assertEqual(obj.live_state.snapshot()['sources'][0]['state'], 'paused')
        obj.session.get.side_effect = None
        with unittest.mock.patch.object(service.time, 'time', return_value=450):
            obj.refresh_sources()
        self.assertEqual(obj.active_sources, [])
        self.assertEqual(obj.live_state.snapshot()['sources'], [])

    def test_failed_poll_retains_artwork_and_recovery_forces_metadata(self):
        obj = service.DisplayService.__new__(service.DisplayService)
        obj.live_state = LiveState(); obj.panels = []
        obj.config = {'media': {'sources': [{'id': 'music'}]}, 'displays': [{'name': 'panel'}]}
        obj.panels = obj.config['displays']
        obj.active_sources = [{'id': 'music', 'title': 'Track'}]
        obj.live_state = service.LiveState()
        obj.live_state.update(obj.active_sources)
        obj.shown = {'panel': ('music', 'Track')}
        obj.stale = True
        obj.fetch_source = Mock(side_effect=service.requests.ConnectionError('temporary outage'))
        with self.assertRaises(service.requests.ConnectionError):
            obj.refresh_sources()
        self.assertEqual(obj.active_sources[0]['title'], 'Track')
        self.assertEqual(obj.shown['panel'], ('music', 'Track'))
        obj.fetch_source = Mock(return_value=dict(obj.active_sources[0]))
        obj.resolve_artwork = lambda source: source
        obj.cache_live_artwork = Mock()
        obj.refresh_sources()
        self.assertFalse(obj.stale)
        self.assertNotIn('panel', obj.shown)
        self.assertEqual(obj.live_state.snapshot()['sources'][0]['title'], 'Track')


if __name__ == '__main__':
    unittest.main()
