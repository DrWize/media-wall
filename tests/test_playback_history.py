import json
import tempfile
import time
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from PIL import Image

from service.playback_history import PlaybackHistory, RETENTION
from service.settings import SettingsStore
from service.web import start_preview


def stream(player='player-1', kind='movie', title='Fixture movie', **fields):
    return {'id': player, 'media_type': kind, 'title': title, 'source_name': 'Fixture input',
            'state': 'playing', **fields}


class HistoryTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.history = PlaybackHistory(directory.name)
        self.now = int(time.time())

    def test_mixed_media_deduplication_restart_and_source_changes(self):
        movie = stream(_artwork_image=Image.new('RGB', (640, 900), 'blue'),
                       artwork_provider='Home Assistant')
        episode = stream('player-2', 'tv', 'First episode', series_title='Fixture series', season=1, episode=1)
        track = stream('player-3', 'music', 'A track', artist='Fixture artist', album='Fixture album')
        self.history.observe([movie, episode, track], self.now)
        self.assertFalse(self.history.path.exists())
        self.history.configure(True)
        self.history.observe([movie, episode, track], self.now)
        history = PlaybackHistory(self.history.path.parent)
        history.observe([movie, episode, {**track, 'state': 'paused'}], self.now + 30)
        entries = history.listing()['entries']
        self.assertEqual([entry['kind'] for entry in entries], ['track', 'episode', 'movie'])
        self.assertEqual(entries[1]['detail'], 'S1 E1 · First episode')
        self.assertFalse(entries[0]['has_image'])
        self.assertTrue(history.image(entries[-1]['id']).startswith(b'\xff\xd8'))
        history.observe([{**movie, 'source_name': 'Different input'}, {**episode, 'episode': 2}], self.now + 60)
        history.observe([track], self.now + 65)
        self.assertEqual(len(history.listing()['entries']), 6)

    def test_disabled_retention_count_image_budget_and_clear(self):
        self.history.configure(True)
        with patch('service.playback_history.ENTRY_LIMIT', 2), patch('service.playback_history.IMAGE_LIMIT', 5), \
                patch('service.playback_history.thumbnail', return_value=b'1234'):
            self.history.observe([stream(title='Expired')], self.now - RETENTION - 1)
            for index in range(3):
                self.history.observe([stream(title=f'Entry {index}')], self.now + index)
            entries = self.history.listing()['entries']
            self.assertEqual([(row['title'], row['has_image']) for row in entries],
                             [('Entry 2', 1), ('Entry 1', 0)])
        self.history.configure(False)
        self.history.observe([stream()], self.now + 10)
        self.assertEqual(len(self.history.listing()['entries']), 2)
        self.history.clear()
        self.assertEqual(self.history.listing(), {'enabled': False, 'entries': []})
        self.assertIsNone(self.history.image(entries[0]['id']))

    def test_admin_only_access_and_csrf(self):
        store = SettingsStore(self.history.path.parent, environ={})
        store.create_admin('fixture', 'fixture-password-123')
        server = start_preview(0, '127.0.0.1', settings=store)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        token, csrf = server.sessions.create('fixture')
        url = f'http://127.0.0.1:{server.server_port}/api/playback-history'

        def request(headers, body=None):
            data = json.dumps(body).encode() if body is not None else None
            with urlopen(Request(url, headers={**headers, 'Content-Type': 'application/json'}, data=data)) as response:
                self.assertEqual(response.headers['Cache-Control'], 'no-store')
                return json.load(response)

        with self.assertRaises(HTTPError) as error:
            request({'Cookie': 'media_wall_display=fixture'})
        self.assertEqual(error.exception.code, 401)
        error.exception.close()
        cookie = {'Cookie': 'esp32_session=' + token}
        body = {'action': 'configure', 'enabled': True}
        with self.assertRaises(HTTPError) as error:
            request(cookie, body)
        self.assertEqual(error.exception.code, 403)
        error.exception.close()
        self.assertTrue(request({**cookie, 'X-CSRF-Token': csrf}, body)['enabled'])
        self.assertEqual(request(cookie)['entries'], [])
