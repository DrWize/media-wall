"""Private JPG uploads used only after programme/native artwork fails."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import threading

from PIL import Image, ImageOps, UnidentifiedImageError


MAX_JPG_BYTES = 2 * 1024 * 1024


def identity(kind, value):
    if kind not in ('app_name', 'app_id', 'channel') or not isinstance(value, str):
        raise ValueError('Choose a channel or app')
    normalized = ' '.join(value.split()).casefold()
    if not normalized or len(normalized) > 160 or any(ord(c) < 32 for c in normalized):
        raise ValueError('Enter a valid channel or app name')
    # A single TV4 logo covers these exact service names, never title substrings.
    if ((kind == 'app_name' and normalized in ('tv4', 'tv4 play')) or
            (kind == 'channel' and normalized == 'tv4')):
        return 'brand:tv4'
    return kind + ':' + normalized


class ChannelLogos:
    def __init__(self, data_root):
        self.root = Path(data_root) / 'channel-logos'
        self.index = self.root / 'index.json'
        self.lock = threading.RLock()

    def records(self):
        try:
            return json.loads(self.index.read_text(encoding='utf-8'))
        except (FileNotFoundError, ValueError):
            return {}

    def _save(self, records):
        self.root.mkdir(parents=True, exist_ok=True)
        temporary = self.index.with_suffix('.tmp')
        temporary.write_text(json.dumps(records, ensure_ascii=False), encoding='utf-8')
        os.chmod(temporary, 0o600)
        os.replace(temporary, self.index)

    def upload(self, kind, value, data):
        key = identity(kind, value)
        if not data or len(data) > MAX_JPG_BYTES:
            raise ValueError('Choose a JPG of at most 2 MB')
        try:
            with Image.open(io.BytesIO(data)) as opened:
                if opened.format != 'JPEG':
                    raise ValueError('Choose a JPG image')
                if opened.width * opened.height > 16_000_000:
                    raise ValueError('Choose a JPG of at most 16 megapixels')
                image = ImageOps.exif_transpose(opened).convert('RGB')
                image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                output = io.BytesIO()
                image.save(output, format='JPEG', quality=92)  # Strip EXIF/other metadata.
                clean = output.getvalue()
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
            raise ValueError('The JPG could not be opened. Choose another image.') from None
        digest = hashlib.sha256(clean).hexdigest()
        record = {'kind': kind, 'value': value.strip(), 'digest': digest,
                  'id': hashlib.sha256(key.encode()).hexdigest()[:24]}
        with self.lock:
            records = self.records()
            if key not in records and len(records) >= 64:
                raise ValueError('Up to 64 channel or app logos are supported')
            self.root.mkdir(parents=True, exist_ok=True)
            path = self.root / (digest + '.jpg')
            temporary = path.with_suffix('.tmp')
            temporary.write_bytes(clean)
            os.chmod(temporary, 0o600)
            os.replace(temporary, path)
            records[key] = record
            self._save(records)
            self._prune(records)
        return record

    def _prune(self, records):
        used = {r['digest'] + '.jpg' for r in records.values()}
        for path in self.root.glob('*.jpg'):
            if path.name not in used:
                path.unlink(missing_ok=True)

    def remove(self, record_id):
        with self.lock:
            records = self.records()
            updated = {k: v for k, v in records.items() if v['id'] != record_id}
            if len(updated) == len(records):
                raise ValueError('Logo was removed already')
            self._save(updated)
            self._prune(updated)

    def public(self):
        return [{k: r[k] for k in ('id', 'kind', 'value')} for r in self.records().values()]

    def _path(self, record):
        digest = record.get('digest', '')
        return self.root / (digest + '.jpg') if re.fullmatch('[a-f0-9]{64}', digest) else None

    def image(self, record_id):
        record = next((r for r in self.records().values() if r['id'] == record_id), None)
        if not record or not re.fullmatch('[a-f0-9]{64}', record.get('digest', '')):
            return None
        try:
            return (self.root / (record['digest'] + '.jpg')).read_bytes()
        except FileNotFoundError:
            return None

    def match(self, source):
        records = self.records()
        for kind, field in (('channel', 'channel'), ('app_id', 'app_id'), ('app_name', 'app_name')):
            value = source.get(field)
            if not value or not isinstance(value, str):
                continue
            try:
                record = records.get(identity(kind, value))
            except ValueError:
                continue
            if not record or not re.fullmatch('[a-f0-9]{64}', record.get('digest', '')):
                continue
            try:
                with Image.open(self.root / (record['digest'] + '.jpg')) as image:
                    logo = ImageOps.contain(image.convert('RGB'), (480, 360), Image.Resampling.LANCZOS)
                canvas = Image.new('RGB', (640, 640), '#08090b')
                canvas.paste(logo, ((640-logo.width)//2, (640-logo.height)//2))
                return record['digest'], canvas
            except (OSError, ValueError):
                continue
        return None
