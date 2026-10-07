import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from service.settings import SessionManager, SESSION_LIFETIME
from service.web import cookie_header


class PersistentSessionTests(unittest.TestCase):
    def test_restart_hash_only_storage_and_logout_revocation(self):
        with tempfile.TemporaryDirectory() as root:
            manager = SessionManager(data_root=root)
            token, csrf = manager.create('admin')
            saved = (Path(root) / 'sessions.json').read_text()
            self.assertNotIn(token, saved)
            restored = SessionManager(data_root=root)
            self.assertEqual(restored.get(token)['csrf'], csrf)
            self.assertIsNone(restored.get(token + 'changed'))
            restored.destroy(token)
            self.assertIsNone(SessionManager(data_root=root).get(token))

    def test_absolute_expiry_is_not_extended_by_use_or_restart(self):
        with tempfile.TemporaryDirectory() as root:
            with patch('service.settings.time.time', return_value=100):
                token, _ = SessionManager(lifetime=10, data_root=root).create('admin')
            with patch('service.settings.time.time', return_value=109):
                self.assertIsNotNone(SessionManager(data_root=root).get(token))
            with patch('service.settings.time.time', return_value=110):
                self.assertIsNone(SessionManager(data_root=root).get(token))

    def test_password_change_and_reset_revoke_after_restart(self):
        with tempfile.TemporaryDirectory() as root:
            account = {'username': 'admin', 'password_hash': 'old-test-hash'}
            admin = lambda: account
            token, _ = SessionManager(data_root=root, admin=admin).create('admin')
            account['password_hash'] = 'new-test-hash'
            self.assertIsNone(SessionManager(data_root=root, admin=admin).get(token))
            token, _ = SessionManager(data_root=root, admin=admin).create('admin')
            account = None
            self.assertIsNone(SessionManager(data_root=root, admin=admin).get(token))
            account = {'username': 'admin', 'password_hash': 'new-test-hash'}
            manager = SessionManager(data_root=root, admin=admin)
            token, _ = manager.create('admin')
            manager.destroy_all()
            self.assertIsNone(SessionManager(data_root=root, admin=admin).get(token))

    def test_corrupt_storage_fails_closed(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'sessions.json'
            for value in ('invalid', '[]', json.dumps({'schema': 1, 'sessions': {'bad': {}}})):
                path.write_text(value)
                self.assertIsNone(SessionManager(data_root=root).get('untrusted'))

    def test_cookie_flags_lifetime_and_deletion(self):
        with patch.dict('os.environ', {'MEDIA_WALL_SECURE_COOKIE': '1'}):
            header = cookie_header('test-token')
            for part in ('HttpOnly', 'SameSite=Strict', 'Secure', 'Path=/', f'Max-Age={SESSION_LIFETIME}'):
                self.assertIn(part, header.split('; '))
            self.assertIn('Max-Age=0', cookie_header('', 0))
        with patch.dict('os.environ', {'MEDIA_WALL_SECURE_COOKIE': '0'}):
            self.assertNotIn('Secure', cookie_header('test-token').split('; '))
