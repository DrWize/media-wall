"""Channel and app logo storage and artwork rendering."""
import hashlib
import io
import json
import os
from pathlib import Path
import re
import threading

from PIL import Image, ImageCms, ImageOps, PngImagePlugin, UnidentifiedImageError


MAX_LOGO_BYTES = 2 * 1024 * 1024
LOGO_BACKGROUND = '#08090b'
FORMATS = {'JPEG': 'jpg', 'PNG': 'png'}
SHARED_DIRECTORY = Path(__file__).with_name('shared-logos')


def identity(kind, value):
    if kind not in ('app_name', 'app_id', 'channel') or not isinstance(value, str):
        raise ValueError('Choose a channel or app')
    normalized = ' '.join(value.split()).casefold()
    if not normalized or len(normalized) > 160 or any(ord(c) < 32 for c in normalized):
        raise ValueError('Enter a valid channel or app name')
    if kind in ('app_name', 'channel') and normalized in ('tv4', 'tv4 play', 'svt', 'svt play'):
        return 'brand:' + normalized
    return kind + ':' + normalized


def shared_logos(directory):
    """Read the reviewed inventory. The registry and assets ship with the app."""
    records = {}
    for entry in json.loads((directory / 'index.json').read_text(encoding='utf-8')):
        key = identity(entry['kind'], entry['value'])
        name = entry['file']
        if (key in records or not re.fullmatch(r'[a-z0-9][a-z0-9-]*\.(?:png|jpg)', name)
                or not all(isinstance(entry.get(field), str) and entry[field].strip()
                           for field in ('source', 'attribution', 'redistribution'))):
            raise ValueError(f'Invalid shared logo entry for {key}')
        records[key] = directory / name
    return records


class ChannelLogos:
    def __init__(self, data_root, shared_directory=SHARED_DIRECTORY):
        self.root = Path(data_root) / 'channel-logos'
        self.index = self.root / 'index.json'
        self.lock = threading.RLock()
        self.shared = shared_logos(shared_directory)

    def records(self):
        try:
            records = json.loads(self.index.read_text(encoding='utf-8'))
        except (FileNotFoundError, ValueError):
            return {}
        legacy = records.get('brand:tv4')
        if legacy and legacy['value'].strip().casefold() == 'tv4 play':
            records.pop('brand:tv4')
            key = 'brand:tv4 play'
            records.setdefault(key, {**legacy, 'id': hashlib.sha256(key.encode()).hexdigest()[:24]})
        return records

    def _save(self, records):
        self.root.mkdir(parents=True, exist_ok=True)
        temporary = self.index.with_suffix('.tmp')
        temporary.write_text(json.dumps(records, ensure_ascii=False), encoding='utf-8')
        os.chmod(temporary, 0o600)
        os.replace(temporary, self.index)

    def upload(self, kind, value, data):
        key = identity(kind, value)
        if not data or len(data) > MAX_LOGO_BYTES:
            raise ValueError('Choose a PNG or JPG of at most 2 MB')
        try:
            with Image.open(io.BytesIO(data)) as opened:
                extension = FORMATS.get(opened.format)
                if extension is None or getattr(opened, 'is_animated', False):
                    raise ValueError('Choose a static PNG or JPG image')
                if opened.width * opened.height > 16_000_000:
                    raise ValueError('Choose an image of at most 16 megapixels')
                image = ImageOps.exif_transpose(opened)
                if extension == 'png':
                    alpha = image.convert('RGBA').getchannel('A')
                    if alpha.getbbox() is None:
                        raise ValueError('Choose a logo with visible pixels')
                    profile = image.info.get('icc_profile')
                    if profile:
                        color = image.convert('L' if image.mode in ('L', 'LA') else 'RGB')
                        image = ImageCms.profileToProfile(color, io.BytesIO(profile),
                                                          ImageCms.createProfile('sRGB'),
                                                          outputMode='RGB')
                    image = image.convert('RGBA')
                    image.putalpha(alpha)
                else:
                    image = image.convert('RGB')
                image.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                image.info.clear()
                output = io.BytesIO()
                if extension == 'png':
                    color_info = PngImagePlugin.PngInfo()
                    color_info.add(b'sRGB', b'\0')
                    image.save(output, format='PNG', pnginfo=color_info)
                else:
                    image.save(output, format='JPEG', quality=92)
                clean = output.getvalue()
        except (UnidentifiedImageError, OSError, Image.DecompressionBombError, ImageCms.PyCMSError):
            raise ValueError('The logo could not be opened. Choose another image.') from None
        digest = hashlib.sha256(clean).hexdigest()
        record = {'kind': kind, 'value': value.strip(), 'digest': digest, 'extension': extension,
                  'id': hashlib.sha256(key.encode()).hexdigest()[:24]}
        with self.lock:
            records = self.records()
            if key not in records and len(records) >= 64:
                raise ValueError('Up to 64 channel or app logos are supported')
            self.root.mkdir(parents=True, exist_ok=True)
            path = self._path(record)
            temporary = path.with_suffix('.tmp')
            temporary.write_bytes(clean)
            os.chmod(temporary, 0o600)
            os.replace(temporary, path)
            records[key] = record
            self._save(records)
            self._prune(records)
        return record

    def _prune(self, records):
        used = {self._path(record) for record in records.values()}
        for extension in FORMATS.values():
            for path in self.root.glob('*.' + extension):
                if path not in used:
                    path.unlink(missing_ok=True)

    def _path(self, record):
        digest = record.get('digest', '')
        extension = record.get('extension', 'jpg')
        if re.fullmatch('[a-f0-9]{64}', digest) and extension in FORMATS.values():
            return self.root / (digest + '.' + extension)
        return None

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

    def image(self, record_id, *, preview=False):
        record = next((r for r in self.records().values() if r['id'] == record_id), None)
        path = self._path(record) if record else None
        if path is None:
            return None
        try:
            if not preview:
                return path.read_bytes()
            output = io.BytesIO()
            self._render(path).save(output, format='PNG')
            return output.getvalue()
        except (OSError, ValueError):
            return None

    @staticmethod
    def _render(path):
        with Image.open(path) as image:
            logo = ImageOps.contain(image.convert('RGBA'), (480, 360), Image.Resampling.LANCZOS)
        canvas = Image.new('RGB', (640, 640), LOGO_BACKGROUND)
        canvas.paste(logo, ((640 - logo.width) // 2, (640 - logo.height) // 2), logo)
        return canvas

    def match(self, source):
        records = self.records()
        keys = []
        for kind, field in (('channel', 'channel'), ('app_id', 'app_id'), ('app_name', 'app_name')):
            value = source.get(field)
            if not value or not isinstance(value, str):
                continue
            try:
                key = identity(kind, value)
            except ValueError:
                continue
            keys.append(key)
            record = records.get(key)
            path = self._path(record) if record else None
            if path is None:
                continue
            try:
                return record['digest'], self._render(path)
            except (OSError, ValueError):
                continue
        for key in keys:
            path = self.shared.get(key)
            if path is not None:
                try:
                    return 'shared:' + path.name, self._render(path)
                except (OSError, ValueError):
                    continue
        return None
