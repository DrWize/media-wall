import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
from urllib.error import HTTPError
from urllib.request import urlopen, Request
import json
from PIL import Image
from service.media import select_source
from service.web import start_preview, SOURCES
from service.timing import TimingLog


class PreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.timing_log = TimingLog(Path(cls.temp.name))
        cls.addClassCleanup(cls.timing_log.close)
        cls.server = start_preview(0, '127.0.0.1', timing_log=cls.timing_log)
        cls.url = 'http://127.0.0.1:' + str(cls.server.server_port)

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def get(self, path):
        with urlopen(self.url + path) as response:
            return response.read()

    def test_selection_wrap_removal_and_empty(self):
        self.assertEqual(select_source(SOURCES, 'tv', True)['id'], 'music')
        self.assertEqual(select_source(SOURCES, 'removed')['id'], 'music')
        self.assertIsNone(select_source([], 'music', True))

    def test_original_artwork_preserves_native_dimensions(self):
        for source in SOURCES:
            with Image.open(io.BytesIO(self.get('/api/artwork/original?source=' + source['id']))) as image:
                self.assertEqual(image.size, source['size'])
                self.assertNotEqual(image.convert('RGB').getpixel((0, 0)), (8, 9, 11))
        with self.assertRaises(HTTPError) as caught:
            self.get('/api/artwork/original?source=unknown')
        self.assertEqual(caught.exception.code, 400)

    def test_browser_selection_is_request_local(self):
        first = json.loads(self.get('/api/preview?selected=music&next=1'))
        self.assertEqual(first['selected']['id'], 'movie')
        self.assertEqual(json.loads(self.get('/api/preview'))['selected']['id'], 'music')
        self.assertIsNone(json.loads(self.get('/api/preview?scenario=idle'))['selected'])

    def test_artwork_dimensions_letterboxing_and_bounds(self):
        for width, height in [(480, 800), (800, 480), (240, 2560), (937, 641)]:
            image = Image.open(io.BytesIO(self.get(f'/api/artwork?source=music&width={width}&height={height}')))
            self.assertEqual(image.size, (width, height))
            self.assertEqual(image.getpixel((0, 0)), (8, 9, 11))
        for query in ['width=99999', 'height=no', 'source=http://example.com']:
            with self.assertRaises(HTTPError) as caught:
                self.get('/api/artwork?' + query)
            self.assertEqual(caught.exception.code, 400)

    def test_static_assets_and_no_mutation_routes(self):
        for path in ['/', '/preview.js', '/preview.css']:
            self.assertTrue(self.get(path))
        settings_html = self.get('/admin').decode()
        self.assertEqual(settings_html.count('data-replace='), 3)
        for secret_id in ('ha-token', 'mqtt-password', 'tmdb-token'):
            self.assertIn(f'id="{secret_id}" type="password" autocomplete="new-password" disabled', settings_html)
        for path in ['/api/config', '/api/command', '/../docker/.env']:
            with self.assertRaises(HTTPError) as caught:
                self.get(path)
            self.assertEqual(caught.exception.code, 404)
        with self.assertRaises(HTTPError) as caught:
            urlopen(Request(self.url + '/api/preview', data=b'{}'))
        self.assertEqual(caught.exception.code, 404)

    def test_panel_capture_only_uses_configured_target(self):
        self.server.displays = ({'name': 'Test panel', 'url': 'http://panel.test'},)
        output = io.BytesIO()
        Image.new('RGB', (480, 800), 'green').save(output, format='BMP')
        response = Mock(status_code=200)
        response.iter_content.return_value = [output.getvalue()]
        try:
            panels = json.loads(self.get('/api/panels'))
            self.assertEqual(panels, [{'id': '0', 'name': 'Test panel'}])
            with patch('service.web.requests.get') as get:
                get.return_value.__enter__.return_value = response
                capture = Image.open(io.BytesIO(self.get('/api/panel-capture?panel=0&url=http://untrusted.test')))
                self.assertEqual(capture.format, 'PNG')
                self.assertEqual(capture.size, (480, 800))
                self.assertEqual(get.call_args.args[0], 'http://panel.test/screenshot?q=0')
                self.assertFalse(get.call_args.kwargs['allow_redirects'])
                # Reading the response can finish before the server thread's
                # finally block releases its capture lock, especially on Linux.
                self.assertTrue(self.server.capture_lock.acquire(timeout=2))
                self.server.capture_lock.release()
                response.status_code = 302
                with self.assertRaises(HTTPError) as caught:
                    self.get('/api/panel-capture?panel=0')
                self.assertEqual(caught.exception.code, 502)
            with self.assertRaises(HTTPError) as caught:
                self.get('/api/panel-capture?panel=-1')
            self.assertEqual(caught.exception.code, 400)
        finally:
            self.server.displays = ()
