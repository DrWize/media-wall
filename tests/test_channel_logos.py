import base64
import io
import json
import tempfile
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image
from service.app import DisplayService
from service.channel_logos import ChannelLogos
from service.providers import MetadataEnricher
from service.settings import SettingsStore
from service.web import start_preview


def jpg(color='red', size=(120, 80)):
    output = io.BytesIO()
    Image.new('RGB', size, color).save(output, format='JPEG')
    return output.getvalue()


class LogoTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = temporary.name
        self.logos = ChannelLogos(self.root)

    def worker(self):
        worker = DisplayService.__new__(DisplayService)
        worker.artwork_image_cache = {}
        worker.artwork_failures = {}
        worker.channel_logos = self.logos
        worker.fetch_image = Mock()
        return worker

    def test_upload_persists_replaces_removes_and_strips_metadata(self):
        record = self.logos.upload('app_name', 'TV4', jpg())
        reopened = ChannelLogos(self.root)
        self.assertIsNotNone(reopened.match({'app_name': 'TV4 Play'}))
        self.assertIsNotNone(reopened.match({'channel': 'TV4', 'app_name': 'IPTV player'}))
        self.assertEqual(len(reopened.public()), 1)
        image = Image.open(io.BytesIO(reopened.image(record['id'])))
        self.assertEqual(image.getexif(), {})
        second = self.logos.upload('app_name', 'tv4 play', jpg('blue'))
        self.assertEqual(second['id'], record['id'])
        self.assertNotEqual(second['digest'], record['digest'])
        self.assertEqual(len(list(self.logos.root.glob('*.jpg'))), 1)
        reopened.remove(second['id'])
        self.assertIsNone(self.logos.match({'app_name': 'TV4'}))
        self.assertEqual(list(self.logos.root.glob('*.jpg')), [])

    def test_invalid_images_limits_and_identity_fields_do_not_write(self):
        png = io.BytesIO()
        Image.new('RGB', (10, 10)).save(png, format='PNG')
        for kind, value, data in (('title', 'TV4', jpg()), ('app_name', '', jpg()),
                                  ('app_name', 'TV4', b'not jpeg'), ('app_name', 'TV4', png.getvalue()),
                                  ('app_name', 'TV4', b'x' * (2*1024*1024 + 1)),
                                  ('app_name', 'TV4', jpg(size=(4100, 4100)))):
            with self.subTest(kind=kind, length=len(data)), self.assertRaises(ValueError):
                self.logos.upload(kind, value, data)
        self.assertFalse(self.logos.index.exists())

    def test_only_exact_brand_or_channel_identity_matches_never_title(self):
        self.logos.upload('app_name', 'TV4', jpg())
        for source in ({'title': 'TV4'}, {'source_name': 'TV4'}, {'app_name': 'Other TV4 app'},
                       {'app_name': 'YouTube'}, {'app_id': 'TV4'}, {}):
            self.assertIsNone(self.logos.match(source))
        self.logos.upload('channel', 'News 7', jpg('blue'))
        self.assertIsNotNone(self.logos.match({'channel': 'NEWS 7', 'app_name': 'TV4'}))

    def test_programme_native_priority_logo_fallback_and_recovery_without_stale_brand(self):
        self.logos.upload('app_name', 'TV4', jpg())
        worker = self.worker()
        source = {'id': 'one', 'title': 'Programme', 'app_name': 'TV4 Play',
                  'image_candidates': [{'transport': 'home_assistant', 'url': '/native', 'provider': 'Home Assistant'}]}
        worker.fetch_image.side_effect = OSError('decode failed')
        with patch('service.app.time.monotonic', return_value=100):
            branded = worker.resolve_artwork(dict(source))
        self.assertEqual(branded['artwork_provider'], 'Channel/app logo')
        self.assertEqual(branded['_artwork_image'].size, (640, 640))
        # Same player switches app while candidate is still in its failure cooldown.
        with patch('service.app.time.monotonic', return_value=101):
            other = worker.resolve_artwork({**source, 'app_name': 'Unknown'})
        self.assertEqual(other['artwork_provider'], 'Playback information (no artwork)')
        self.assertNotEqual(other['_artwork_key'], branded['_artwork_key'])
        worker.fetch_image.side_effect = None
        worker.fetch_image.return_value = Image.new('RGB', (100, 150), 'green')
        with patch('service.app.time.monotonic', return_value=130):
            recovered = worker.resolve_artwork(dict(source))
        self.assertEqual(recovered['artwork_provider'], 'Home Assistant')
        self.assertNotEqual(recovered['_artwork_key'], branded['_artwork_key'])

    def test_service_title_is_not_a_tmdb_programme(self):
        enricher = MetadataEnricher({'tmdb': {'token': 'synthetic-fixture'}}, self.root)
        with patch.object(enricher, '_plex', return_value=[]), patch.object(enricher, '_tmdb_details') as lookup:
            result = enricher.enrich({'id': 'one', 'title': 'TV4 Play', 'media_type': 'movie'})
        lookup.assert_not_called()
        self.assertNotIn('tmdb_image', result)

    def test_same_player_title_and_native_url_does_not_cache_previous_app_artwork(self):
        worker = self.worker()
        source = {'id': 'one', 'title': 'Playback', 'app_name': 'TV4 Play',
                  'image_candidates': [{'transport': 'home_assistant', 'url': '/shared-proxy', 'provider': 'Home Assistant'}]}
        worker.fetch_image.side_effect = [Image.new('RGB', (100, 150), 'red'), OSError('new app has no art')]
        first = worker.resolve_artwork(dict(source))
        other = worker.resolve_artwork({**source, 'app_name': 'Unknown'})
        self.assertEqual(worker.fetch_image.call_count, 2)
        self.assertEqual(other['artwork_provider'], 'Playback information (no artwork)')
        self.assertNotEqual(first['_artwork_key'], other['_artwork_key'])


class LogoApiTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.store = SettingsStore(temporary.name, environ={})
        self.store.create_admin('fixture', 'fixture-password-123')
        self.server = start_preview(0, '127.0.0.1', settings=self.store)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        self.token, self.csrf = self.server.sessions.create('fixture')

    def request(self, path, payload=None, cookie=True, csrf=True):
        headers = {'Cookie': 'esp32_session=' + self.token} if cookie else {}
        if csrf:
            headers['X-CSRF-Token'] = self.csrf
        if payload is not None:
            headers['Content-Type'] = 'application/json'
        with urlopen(Request(self.url + path, headers=headers,
                             data=json.dumps(payload).encode() if payload is not None else None)) as response:
            return response.read()

    def test_admin_upload_preview_remove_and_settings_preservation(self):
        before = self.store.snapshot()
        listing = json.loads(self.request('/api/channel-logos'))
        self.assertEqual(listing['identities'][0]['label'], 'TV4 / TV4 Play')
        result = json.loads(self.request('/api/channel-logos/upload', {
            'kind': 'app_name', 'value': 'TV4', 'jpg': base64.b64encode(jpg()).decode()}))
        preview = self.request('/api/channel-logos/image?id=' + result['id'])
        self.assertEqual(Image.open(io.BytesIO(preview)).format, 'JPEG')
        self.request('/api/channel-logos/remove', {'id': result['id']})
        self.assertEqual(self.store.snapshot(), before)
        self.assertEqual(json.loads(self.request('/api/channel-logos'))['logos'], [])

    def test_auth_csrf_invalid_jpg_and_path_are_rejected(self):
        payload = {'kind': 'app_name', 'value': 'TV4', 'jpg': 'invalid'}
        for path, body, cookie, csrf, status in (
            ('/api/channel-logos', None, False, False, 401),
            ('/api/channel-logos/upload', payload, False, False, 401),
            ('/api/channel-logos/upload', payload, True, False, 403),
            ('/api/channel-logos/upload', payload, True, True, 400),
            ('/api/channel-logos/image?id=../../settings.json', None, True, True, 404)):
            with self.subTest(path=path), self.assertRaises(HTTPError) as error:
                self.request(path, body, cookie, csrf)
            self.assertEqual(error.exception.code, status)
