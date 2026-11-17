from tests.fixtures import legacy_store
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import requests
from PIL import Image

from service.admin_client import AdminClient, AdminAPIError, main, read_credentials
from service.settings import SettingsStore
from service.web import start_preview


class AdminClientTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.store = legacy_store(self.directory.name)
        self.store.create_admin('api-user', 'private-test-password')
        self.server = start_preview(0, '127.0.0.1', settings=self.store)
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        self.client = AdminClient(self.url)
        self.client.login('api-user', 'private-test-password')
        self.credentials = Path(self.directory.name, 'credentials.json')
        self.credentials.write_text(json.dumps({'url': self.url, 'username': 'api-user',
                                               'password': 'private-test-password'}), encoding='utf-8')

    def tearDown(self):
        self.client.close()
        self.server.shutdown()
        self.server.server_close()
        self.directory.cleanup()

    def run_cli(self, *args):
        output, error = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(error), patch.dict(
                'os.environ', {'NOWPLAYING_PASSWORD': '', 'NOWPLAYING_USERNAME': '', 'NOWPLAYING_URL': ''}):
            code = main(['--credentials-file', str(self.credentials), *args])
        return code, output.getvalue(), error.getvalue()

    def json_file(self, name, value):
        path = Path(self.directory.name, name)
        path.write_text(json.dumps(value), encoding='utf-8')
        return str(path)

    def test_headless_display_crud(self):
        original = self.client.settings()['display']
        second = {'name':'Bedroom', 'node':'bedroom', 'url':'http://bedroom.test',
                  'source_ids':[self.client.settings()['sources'][0]['id']]}
        with patch('service.web.requests.get') as get:
            self.client.upsert_display(second)
            get.assert_called_once_with('http://bedroom.test/api/config/gui/', timeout=8)
        self.assertEqual(self.client.settings()['displays'][0], original)
        self.client.upsert_display({'node':'bedroom', 'name':'Bedroom display'})
        self.assertEqual(self.client.settings()['displays'][1]['name'], 'Bedroom display')
        self.client.remove_display('bedroom')
        self.assertEqual(self.client.settings()['displays'], [original])
        with self.assertRaises(AdminAPIError): self.client.remove_display(original['node'])

    def test_headless_crud_preserves_other_sources_and_slot_preferences(self):
        original = self.client.settings()['sources'][0]
        self.client.upsert_source({'id': 'kitchen', 'label': 'Kitchen',
                                  'music': {'entity': 'media_player.kitchen', 'music_artwork_priority': 'track_first'}})
        self.client.upsert_source({'id': 'kitchen', 'label': 'Kitchen pair',
                                  'video': {'entity': 'media_player.kitchen_tv', 'artwork_priority': 'plex_first'}})
        self.client.upsert_source({'id': 'kitchen', 'video': {'entity': 'media_player.new_tv'}})
        sources = self.client.settings()['sources']
        self.assertEqual(sources[0], original)
        self.assertEqual(sources[1]['music']['music_artwork_priority'], 'track_first')
        self.assertEqual(sources[1]['video']['artwork_priority'], 'plex_first')
        self.client.upsert_source({'id': 'kitchen', 'video': None})
        self.assertIsNone(self.client.settings()['sources'][1]['video'])
        stable = self.store.snapshot()
        with self.assertRaises(AdminAPIError):
            self.client.upsert_source({'id': 'kitchen', 'music': None})
        self.assertEqual(self.store.snapshot(), stable)
        self.client.remove_source('kitchen')
        self.assertEqual(self.client.settings()['sources'], [original])
        with self.assertRaises(AdminAPIError):
            self.client.remove_source(original['id'])
        with self.assertRaises(AdminAPIError):
            self.client.remove_source('missing')

    def test_cli_settings_apply_source_display_discovery_and_test_without_browser(self):
        original_display = self.store.public()['display']
        source = self.json_file('source.json', {'id': 'office', 'label': 'Office',
                                               'video': {'entity': 'media_player.office'}})
        code, output, error = self.run_cli('source-set', source)
        self.assertEqual((code, error), (0, ''))
        self.assertNotIn('private-test-password', output)
        display = self.json_file('display.json', {'name': 'Office display'})
        self.assertEqual(self.run_cli('display-set', display)[0], 0)
        self.assertEqual(self.store.public()['display']['name'], 'Office display')
        for key in ('url', 'node'):
            self.assertEqual(self.store.public()['display'][key], original_display[key])
        settings_patch = self.json_file('settings.json', {'connections': {'tmdb': {'token': 'private-provider-secret'}}})
        self.assertEqual(self.run_cli('apply', settings_patch)[0], 0)
        code, output, error = self.run_cli('settings')
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(output)['connections']['tmdb']['token_configured'])
        self.assertNotIn('private-provider-secret', output)
        self.assertNotIn('csrf', output)
        self.assertEqual(len(self.server.sessions.sessions), 1)  # Only the setUp client remains.
        with patch('service.web._media_players', return_value=[{'entity': 'media_player.office', 'label': 'Kök 🎵', 'available': True}]):
            code, output, error = self.run_cli('players')
            self.assertEqual(json.loads(output)['players'][0]['label'], 'Kök 🎵')
            self.assertTrue(output.isascii())
        with patch('service.web._test_connection') as test:
            override = self.json_file('test.json', {'connections': {'home_assistant': {'url': 'http://override.test'}}})
            code, output, error = self.run_cli('test', 'home_assistant', '--file', override)
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(output)['message'], 'Connection successful')
            self.assertEqual(test.call_args[0][0]['connections']['home_assistant']['url'], 'http://override.test')
            self.assertNotEqual(self.store.snapshot()['connections']['home_assistant']['url'], 'http://override.test')
        self.assertEqual(self.run_cli('source-remove', 'office')[0], 0)

    def test_auth_failures_logout_and_errors_do_not_disclose_credentials(self):
        anonymous = AdminClient(self.url)
        with self.assertRaisesRegex(AdminAPIError, 'HTTP 401'):
            anonymous.settings()
        with self.assertRaisesRegex(AdminAPIError, 'HTTP 401'):
            anonymous.login('api-user', 'wrong-password')
        anonymous.close()
        client = AdminClient(self.url)
        client.login('api-user', 'private-test-password')
        session_count = len(self.server.sessions.sessions)
        client.close()
        self.assertEqual(len(self.server.sessions.sessions), session_count - 1)
        invalid = self.json_file('invalid.json', {'sources': []})
        stable = self.store.snapshot()
        code, output, error = self.run_cli('apply', invalid)
        self.assertEqual(code, 1)
        self.assertEqual(output, '')
        self.assertIn('at least one media source', error)
        self.assertEqual(self.store.snapshot(), stable)
        with patch.object(self.client.session, 'request', side_effect=requests.ConnectionError('private-test-password')):
            with self.assertRaises(AdminAPIError) as caught:
                self.client.settings()
            self.assertNotIn('private-test-password', str(caught.exception))

    def test_credentials_colons_exact_json_password_and_url_validation(self):
        legacy = Path(self.directory.name, 'legacy.txt')
        legacy.write_text('URL: http://localhost:8080/admin\nUsername: user\nPassword: a:b:c\n')
        self.assertEqual(read_credentials(legacy)['password'], 'a:b:c')
        exact = self.json_file('exact.json', {'password': ' spaces preserved '})
        self.assertEqual(read_credentials(exact)['password'], ' spaces preserved ')
        self.assertEqual(AdminClient('http://localhost:8080/admin').url, 'http://localhost:8080')
        for url in ('file:///secret', 'http://user:password@localhost:8080', 'http://localhost:8080/other'):
            with self.assertRaises(AdminAPIError):
                AdminClient(url)

    def test_preview_capture_and_plex_commands_share_authenticated_api(self):
        self.assertEqual(json.loads(self.run_cli('auth-status')[1])['authenticated'], False)
        self.assertEqual(json.loads(self.run_cli('panels')[1])[0]['id'], '0')
        self.assertIn('sources', json.loads(self.run_cli('preview')[1]))
        encoded = io.BytesIO()
        Image.new('RGB', (12, 20), 'green').save(encoded, format='PNG')
        from unittest.mock import Mock
        response = Mock()
        response.status_code = 200
        response.iter_content.return_value = [encoded.getvalue()]
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        destination = Path(self.directory.name, 'capture.png')
        with patch('service.web.requests.get', return_value=response):
            code, output, error = self.run_cli('capture', '--output', str(destination))
        self.assertEqual((code, error), (0, ''))
        self.assertTrue(json.loads(output)['ok'])
        with Image.open(destination) as capture:
            self.assertEqual(capture.size, (12, 20))
        with patch('service.web.start_plex_signin', return_value={
                'id': 7, 'code': 'private-pin', 'auth_url': 'https://app.plex.tv/auth'}):
            self.assertEqual(json.loads(self.run_cli('plex-start')[1])['id'], '7')
        with patch('service.web.check_plex_signin', return_value='private-plex-token'):
            code, output, error = self.run_cli('plex-check', '7')
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(output)['connected'])
        self.assertNotIn('private-plex-token', output)
        self.assertEqual(self.store.snapshot()['connections']['plex']['token'], 'private-plex-token')


if __name__ == '__main__':
    unittest.main()
