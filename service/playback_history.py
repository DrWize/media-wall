"""Private, opt-in history from successful live playback observations."""
from contextlib import contextmanager
import io
import json
import os
from pathlib import Path
import sqlite3
import threading
import time

from PIL import Image, ImageOps


RETENTION = 30 * 24 * 60 * 60
ENTRY_LIMIT = 250
IMAGE_LIMIT = 25 * 1024 * 1024
RESUME_WINDOW = 120


def text(source, field):
    value = source.get(field)
    return str(value).strip()[:300] if isinstance(value, (str, int)) else ''


def playback_entry(source):
    kind = {'movie': 'movie', 'tv': 'episode', 'music': 'track'}.get(source.get('media_type'))
    title = text(source, 'title')
    player = text(source, 'id')
    if not (kind and title and player):
        return None
    fields = ('season', 'episode', 'episode_title') if kind == 'episode' else (
        ('artist', 'album') if kind == 'track' else ('year',))
    details = [text(source, field) for field in fields]
    if kind == 'episode' and text(source, 'series_title'):
        details[2] = details[2] or title
        title = text(source, 'series_title')
    label = text(source, 'label')
    source_name = text(source, 'source_name') or text(source, 'app_name') or label or player
    display_source = f'{label} · {source_name}' if label and label != source_name else source_name
    stream_source = [text(source, field) for field in ('app_id', 'app_name', 'channel', 'source_name')]
    key = json.dumps([kind, title, details, stream_source], ensure_ascii=False)
    if kind == 'episode' and details[0] and details[1]:
        details = [f'S{details[0]} E{details[1]}', details[2]]
    return player, key, kind, title, ' · '.join(filter(None, details)), display_source


def thumbnail(source):
    image = source.get('_artwork_image')
    provider = source.get('artwork_provider')
    if image is None or not provider or provider in ('Playback information (no artwork)', 'Channel/app logo'):
        return None
    try:
        resized = ImageOps.contain(image.convert('RGB'), (320, 320), Image.Resampling.LANCZOS)
        output = io.BytesIO()
        resized.save(output, format='JPEG', quality=82)
        return output.getvalue()
    except (OSError, ValueError):
        return None


class PlaybackHistory:
    def __init__(self, data_root):
        self.path = Path(data_root) / 'playback-history.sqlite3'
        self.lock = threading.Lock()

    @contextmanager
    def database(self):
        with self.lock:
            if not self.path.exists():
                self.path.parent.mkdir(parents=True, exist_ok=True)
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
                os.close(fd)
            db = sqlite3.connect(self.path)
            try:
                with db:
                    db.execute('PRAGMA secure_delete = ON')
                    db.execute('CREATE TABLE IF NOT EXISTS collection (id INTEGER PRIMARY KEY CHECK (id=1), enabled INTEGER)')
                    db.execute('''CREATE TABLE IF NOT EXISTS entries (
                        id INTEGER PRIMARY KEY AUTOINCREMENT, player TEXT, media_key TEXT, kind TEXT,
                        title TEXT, detail TEXT, source TEXT, started INTEGER, seen INTEGER,
                        active INTEGER, image BLOB)''')
                    yield db
            finally:
                db.close()

    @staticmethod
    def enabled(db):
        return db.execute('SELECT enabled FROM collection WHERE id=1').fetchone() == (1,)

    def configure(self, enabled):
        with self.database() as db:
            db.execute('INSERT OR REPLACE INTO collection VALUES (1, ?)', (int(enabled),))
            if not enabled:
                db.execute('UPDATE entries SET active=0 WHERE active=1')

    def clear(self):
        if self.path.exists():
            with self.database() as db:
                db.execute('DELETE FROM entries')

    def prune(self, db, now):
        db.execute('DELETE FROM entries WHERE started < ?', (now - RETENTION,))
        db.execute('DELETE FROM entries WHERE id IN (SELECT id FROM entries ORDER BY id DESC LIMIT -1 OFFSET ?)',
                   (ENTRY_LIMIT,))
        remaining = IMAGE_LIMIT
        for entry_id, size in db.execute('SELECT id, length(image) FROM entries WHERE image IS NOT NULL ORDER BY id DESC'):
            if size <= remaining:
                remaining -= size
            else:
                db.execute('UPDATE entries SET image=NULL WHERE id=?', (entry_id,))

    def observe(self, sources, now=None):
        if not self.path.exists():
            return
        now = int(time.time()) if now is None else now
        with self.database() as db:
            if not self.enabled(db):
                return
            db.execute('DELETE FROM entries WHERE started < ?', (now - RETENTION,))
            active = {player: (entry_id, key, has_image) for player, entry_id, key, has_image in db.execute(
                'SELECT player, id, media_key, image IS NOT NULL FROM entries WHERE active=1 AND seen>=?',
                (now - RESUME_WINDOW,))}
            ongoing = []
            for source in sources:
                entry = playback_entry(source)
                state = source.get('state')
                if not entry or state not in ('playing', 'paused', 'buffering'):
                    continue
                player, key = entry[:2]
                previous = active.get(player)
                if previous and previous[1] == key:
                    entry_id, _, has_image = previous
                    image = None if has_image else thumbnail(source)
                    db.execute('UPDATE entries SET seen=?, image=coalesce(image, ?) WHERE id=?',
                               (now, image, entry_id))
                    ongoing.append(entry_id)
                elif state == 'playing':
                    row = db.execute('''INSERT INTO entries
                        (player, media_key, kind, title, detail, source, started, seen, active, image)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?)''',
                                     (*entry, now, now, thumbnail(source)))
                    ongoing.append(row.lastrowid)
            placeholders = ','.join('?' for _ in ongoing)
            db.execute(f'UPDATE entries SET active=0 WHERE active=1 AND id NOT IN ({placeholders})', ongoing)
            self.prune(db, now)

    def listing(self):
        if not self.path.exists():
            return {'enabled': False, 'entries': []}
        with self.database() as db:
            self.prune(db, int(time.time()))
            db.row_factory = sqlite3.Row
            rows = db.execute('''SELECT id, kind, title, detail, source, started, image IS NOT NULL AS has_image
                                 FROM entries ORDER BY id DESC''').fetchall()
            db.row_factory = None
            return {'enabled': self.enabled(db), 'entries': [dict(row) for row in rows]}

    def image(self, entry_id):
        if not self.path.exists():
            return None
        with self.database() as db:
            row = db.execute('SELECT image FROM entries WHERE id=? AND started>=?',
                             (entry_id, int(time.time()) - RETENTION)).fetchone()
            return row[0] if row else None
