import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image
from service.settings import SettingsStore
from service.state import LiveState
from service.web import start_preview


class CompanionEngineTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = temporary.name
        self.store = SettingsStore(self.root, environ={})
        config = self.store.snapshot()
        config['media']['sources'] = [{'id': 'assigned', 'label': 'Fixture',
                                      'video': {'entity': 'media_player.fixture', 'kind': 'apple_tv'}}]
        config['displays'] = [{'id': 'one', 'type': 'web', 'name': 'One', 'source_ids': ['assigned']},
                              {'id': 'two', 'type': 'web', 'name': 'Two', 'source_ids': ['assigned']}]
        self.store.save(config)
        self.live = LiveState()
        self.live.update([{'id': 'assigned', 'title': 'Current programme', 'ha_image': 'private'},
                          {'id': 'other', 'title': 'Unassigned'}])
        self.live.put_artwork('assigned', Image.new('RGB', (200, 300), 'red'))
        self.server = start_preview(0, '127.0.0.1', settings=self.store, live_state=self.live)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        self.token = self.store.snapshot()['displays'][0]['web_token']

    def get(self, path, token=None, headers=None):
        request = Request(self.url + path, headers={**(headers or {}),
                          **({'Authorization': 'Bearer ' + token} if token else {})})
        with urlopen(request) as response:
            return response.status, response.read(), dict(response.headers)

    def test_info_state_and_artwork_are_display_scoped_without_admin(self):
        _, body, headers = self.get('/api/companion/one/info', self.token)
        info = json.loads(body)
        self.assertEqual(info['protocol'], 1)
        self.assertEqual(info['display_id'], 'one')
        self.assertEqual(info['installation_id'], SettingsStore(self.root, environ={}).snapshot()['installation_id'])
        self.assertNotIn(self.token, body.decode())
        self.assertEqual(headers['X-Frame-Options'], 'DENY')
        _, body, _ = self.get('/api/companion/one/state?selected=other&next=1', self.token)
        state = json.loads(body)
        self.assertEqual([s['id'] for s in state['sources']], ['assigned'])
        self.assertEqual(state['selected']['id'], 'assigned')
        self.assertNotIn('private', body.decode())
        self.assertEqual(state['modules'], ['media'])
        _, body, headers = self.get('/api/companion/one/artwork?source=assigned', self.token)
        self.assertEqual(headers['Content-Type'], 'image/png')
        self.assertEqual(Image.open(io.BytesIO(body)).size, (800, 800))

    def test_wrong_display_unassigned_artwork_arbitrary_operations_and_revocation(self):
        for path, token, status in (
            ('/api/companion/one/state', None, 403),
            ('/api/companion/one/state', 'invalid-é', 403),
            ('/api/companion/two/state', self.token, 403),
            ('/api/companion/one/artwork?source=other', self.token, 404),
            ('/api/companion/one/settings', self.token, 404),
            ('/api/settings', self.token, 401)):
            with self.subTest(path=path), self.assertRaises(HTTPError) as error:
                self.get(path, token)
            self.assertEqual(error.exception.code, status)
        self.store.rotate_web_token('one')
        with self.assertRaises(HTTPError) as error:
            self.get('/api/companion/one/state', self.token)
        self.assertEqual(error.exception.code, 403)

    def test_display_cookie_and_admin_cookie_cannot_substitute_for_bearer_grant(self):
        self.store.create_admin('fixture', 'fixture-password-123')
        admin, _ = self.server.sessions.create('fixture')
        for cookie in ('wall_one=' + self.token, 'esp32_session=' + admin):
            with self.assertRaises(HTTPError) as error:
                self.get('/api/companion/one/state', headers={'Cookie': cookie})
            self.assertEqual(error.exception.code, 403)


if __name__ == '__main__':
    unittest.main()
