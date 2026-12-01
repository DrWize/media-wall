"""Scoped credentials for channel-logo automation."""
import hashlib
import secrets
import sqlite3
import time
from contextlib import closing


class LogoAPIKeys:
    def __init__(self, root):
        self.path = root / 'logo-api-keys.sqlite3'

    def connect(self):
        db = sqlite3.connect(self.path)
        db.execute("""CREATE TABLE IF NOT EXISTS keys (
            id TEXT PRIMARY KEY, digest TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL, expires_at INTEGER
        )""")
        return db

    def listing(self):
        with closing(self.connect()) as db:
            db.row_factory = sqlite3.Row
            return [dict(row) for row in db.execute(
                'SELECT id, name, expires_at FROM keys ORDER BY name, id')]

    def create(self, name, expires_in_days):
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 80:
            raise ValueError('Enter a key name between 1 and 80 characters')
        if expires_in_days is not None and (
            type(expires_in_days) is not int or not 1 <= expires_in_days <= 365
        ):
            raise ValueError('Choose an expiry between 1 and 365 days')
        token = 'mwk_' + secrets.token_urlsafe(32)
        identifier = secrets.token_hex(16)
        expires_at = None if expires_in_days is None else int(time.time()) + expires_in_days * 86400
        with closing(self.connect()) as db, db:
            db.execute('INSERT INTO keys VALUES (?, ?, ?, ?)',
                       (identifier, self.digest(token), name.strip(), expires_at))
        return {'id': identifier, 'token': token, 'expires_at': expires_at}

    def revoke(self, identifier):
        if not isinstance(identifier, str) or len(identifier) != 32:
            raise ValueError('Choose an API key to revoke')
        with closing(self.connect()) as db, db:
            db.execute('DELETE FROM keys WHERE id = ?', (identifier,))

    def allows(self, token):
        if not token.startswith('mwk_') or len(token) != 47 or not self.path.is_file():
            return False
        with closing(self.connect()) as db:
            return db.execute(
                'SELECT 1 FROM keys WHERE digest = ? AND (expires_at IS NULL OR expires_at > ?)',
                (self.digest(token), time.time())).fetchone() is not None

    @staticmethod
    def digest(token):
        return hashlib.sha256(token.encode()).hexdigest()
