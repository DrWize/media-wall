"""Monotonic duration logs. Callers supply identifiers, never URLs or secrets."""
import json
import time
import math
import re
import threading
import logging
from logging.handlers import RotatingFileHandler
from datetime import datetime, timezone
from pathlib import Path
from contextlib import contextmanager

_store = None


class TimingLog:
    MAX_BYTES = 5 * 1024 * 1024
    BACKUPS = 4

    def __init__(self, root):
        self.path = Path(root) / 'logs' / 'timing.jsonl'
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.handler = RotatingFileHandler(self.path, maxBytes=self.MAX_BYTES,
                                          backupCount=self.BACKUPS, encoding='utf-8')

    def append(self, record, origin='service', display=None):
        record = {**record, 'timestamp': datetime.now(timezone.utc).isoformat(), 'origin': origin}
        if display is not None:
            record['display'] = display
        with self.lock:
            self.handler.emit(logging.LogRecord('timing', logging.INFO, '', 0,
                                               json.dumps(record), (), None))

    def recent(self, limit=200, category='all'):
        if category not in ('all', 'poster', 'plant', 'media', 'movie', 'totals'):
            raise ValueError('Invalid timing category')
        limit = max(1, min(500, limit))
        records = []
        with self.lock:
            for path in [self.path] + [Path(str(self.path) + '.' + str(i)) for i in range(1, self.BACKUPS + 1)]:
                if not path.exists():
                    continue
                # Files are bounded; stop as soon as enough recent matches are found.
                for line in reversed(path.read_text(encoding='utf-8').splitlines()):
                    try:
                        item = json.loads(line)
                    except ValueError:
                        continue
                    # Earlier versions timed cached thumbnail lookups on every poll.
                    # Retain the files, but do not present those as downloads in Admin.
                    if item.get('event') == 'plant.thumbnail_download_resize' and item.get('cached') is True:
                        continue
                    if category == 'all' or (category == 'totals' and item.get('event') in ('movie.total', 'plants.page_total')) or item.get('event', '').startswith(category):
                        records.append(item)
                    if len(records) >= limit:
                        return records
        return records

    def close(self):
        self.handler.close()


def configure(root):
    global _store
    _store = TimingLog(root)
    return _store


BROWSER_EVENTS = {'poster.browser_detected_to_load', 'poster.preview_detected_to_load',
                  'plants.browser_fetch', 'plants.browser_dom_render', 'plants.browser_fetch_to_dom',
                  'plants.browser_next_frame', 'plant.browser_thumbnail_load'}


def browser_records(data):
    """Accept only known timing fields, never arbitrary browser log text."""
    rows = data.get('records') if isinstance(data, dict) else None
    if not isinstance(rows, list) or not 1 <= len(rows) <= 50:
        raise ValueError('Invalid timing batch')
    cleaned = []
    for row in rows:
        if not isinstance(row, dict) or row.get('event') not in BROWSER_EVENTS:
            raise ValueError('Invalid timing event')
        seconds = row.get('seconds')
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or not 0 <= seconds <= 86400:
            raise ValueError('Invalid timing duration')
        item = {'event': row['event'], 'seconds': round(seconds, 4)}
        if row.get('outcome') in ('ok', 'failed'):
            item['outcome'] = row['outcome']
        if isinstance(row.get('plant'), str) and re.fullmatch(r'plant\.[a-z0-9_]{1,100}', row['plant']):
            item['plant'] = row['plant']
        if isinstance(row.get('plants'), int) and not isinstance(row['plants'], bool) and 0 <= row['plants'] <= 10000:
            item['plants'] = row['plants']
        cleaned.append(item)
    return cleaned


def elapsed(event, started, **fields):
    record = dict(event=event, seconds=round(time.perf_counter() - started, 4), **fields)
    write_record(record)


def write_record(record):
    print('[timing] ' + json.dumps(record), flush=True)
    if _store:
        _store.append(record, origin=record.get('origin', 'service'))


@contextmanager
def measure(event, **fields):
    started = time.perf_counter()
    try:
        yield
    except BaseException:
        elapsed(event, started, outcome='failed', **fields)
        raise
    else:
        elapsed(event, started, outcome='ok', **fields)
