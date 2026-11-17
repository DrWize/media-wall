"""Read-only plant discovery, normalized state and bounded thumbnail caching."""
from __future__ import annotations
from service.settings import display_feature_enabled
import copy
import hashlib
import io
import json
import os
import queue
import re
import threading
import time
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import requests
from service.native_style import style_pages
from service.native_menu import menu_objects
from service.timing import measure, elapsed
from PIL import Image, ImageDraw, ImageOps

COLORS = {'ok': '#80d69b', 'warning': '#f5b342', 'unavailable': '#a6adb6'}
METRICS = {'moisture': 'moisture', 'temperature': 'temperature', 'conductivity': 'conductivity',
           'illuminance': 'light', 'humidity': 'humidity', 'co2': 'CO2',
           'soil_temperature': 'soil temperature', 'dli': 'daily light', 'vpd': 'VPD'}


def warning_text(metric, status):
    status = str(status or '').strip().lower()
    if status in ('', 'ok', 'none', 'unknown', 'unavailable'):
        return None
    label = METRICS.get(metric, str(metric).replace('_', ' '))
    return (status.capitalize() + ' ' + label) if status in ('low', 'high') else label.capitalize() + ': ' + status


def normalize(state, number):
    attrs = state.get('attributes') or {}
    available = state.get('state') not in ('unknown', 'unavailable', None)
    warnings = []
    problems = attrs.get('problems')
    if isinstance(problems, list):
        for problem in problems:
            if isinstance(problem, dict):
                text = warning_text(problem.get('sensor_type', 'plant'), problem.get('status'))
                if text and text not in warnings:
                    warnings.append(text)
    else:
        for metric in METRICS:
            text = warning_text(metric, attrs.get(metric + '_status'))
            if text and text not in warnings:
                warnings.append(text)
    if available and state.get('state') == 'problem' and not warnings:
        warnings = ['Warning']
    if not available:
        severity, messages = 'unavailable', ['Unavailable']
    elif warnings:
        severity, messages = 'warning', warnings
    elif state.get('state') == 'ok':
        severity, messages = 'ok', ['OK']
    else:
        severity, messages = 'unavailable', ['Unavailable']
    return {'entity_id': state['entity_id'], 'number': number,
            'name': str(attrs.get('species') or attrs.get('friendly_name') or state['entity_id']),
            'available': available, 'severity': severity, 'messages': messages, 'thumbnail_version': None, 'thumbnail_status': 'pending'}


def status_text(plant, now=None, limit=24):
    """Cycle complete warnings, without hiding any warning behind truncation."""
    messages = plant['messages']
    joined = '; '.join(messages)
    if len(joined) <= limit:
        return joined
    index = int((time.time() if now is None else now) // 5) % len(messages)
    return messages[index]


def placeholder():
    image = Image.new('RGB', (48, 48), '#27312c')
    draw = ImageDraw.Draw(image)
    draw.line((24, 12, 24, 32), fill='#a6adb6', width=2)
    draw.ellipse((10, 10, 24, 22), fill='#a6adb6')
    draw.ellipse((24, 7, 38, 19), fill='#a6adb6')
    draw.polygon([(15, 30), (33, 30), (30, 41), (18, 41)], fill='#a6adb6')
    out = io.BytesIO(); image.save(out, 'PNG')
    return out.getvalue()


class PlantNumbers:
    def __init__(self, root):
        self.path = Path(root) / 'plant-numbers.json'
        self.numbers = json.loads(self.path.read_text(encoding='utf-8')) if self.path.exists() else {}
        if not isinstance(self.numbers, dict) or any(not isinstance(n, int) or isinstance(n, bool) or n < 1 for n in self.numbers.values()) or len(set(self.numbers.values())) != len(self.numbers):
            raise ValueError('Plant number assignments need recovery')

    def assign(self, entities):
        before = dict(self.numbers)
        # Reserve numeric identities before assigning plants without numeric names.
        for entity in sorted(entities, key=lambda e: (int(e.rsplit('_', 1)[-1]) if re.fullmatch(r'plant\.plant_\d+', e) else 10**12, e)):
            if entity in self.numbers:
                continue
            number = int(entity.rsplit('_', 1)[-1]) if re.fullmatch(r'plant\.plant_[1-9]\d*', entity) else 0
            if not number or number in self.numbers.values():
                number = max(self.numbers.values(), default=0) + 1
            self.numbers[entity] = number
        if self.numbers != before:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            temp = self.path.with_suffix('.tmp')
            temp.write_text(json.dumps(self.numbers, sort_keys=True), encoding='utf-8')
            os.replace(temp, self.path)
        return self.numbers


class WatercanState:
    def __init__(self, clock=time.time, stale_seconds=600):
        self.clock = clock
        self.stale_seconds = stale_seconds
        self.lock = threading.RLock()
        self.plants = []
        self.last_success = None
        self.images = {}

    def publish(self, plants, images, success=None):
        with self.lock:
            self.plants = copy.deepcopy(plants)
            versions = {p['thumbnail_version'] for p in plants}
            self.images = {key: data for key, data in images.items() if key in versions}
            self.last_success = self.clock() if success is None else success

    def snapshot(self):
        with self.lock:
            stale = self.last_success is None or self.clock() - self.last_success >= self.stale_seconds
            return {'plants': copy.deepcopy(self.plants), 'last_success': self.last_success,
                    'stale': stale, 'connecting': self.last_success is None}

    def image(self, entity):
        with self.lock:
            plant = next((p for p in self.plants if p['entity_id'] == entity), None)
            return self.images.get(plant['thumbnail_version']) if plant else None


class PlantWorker:
    INTERVAL = 300
    MAX_IMAGE_BYTES = 8 * 1024 * 1024
    MAX_CACHE = 128

    def __init__(self, settings, state, root, session=None, clock=time.time):
        self.settings, self.state, self.clock = settings, state, clock
        self.numbers = PlantNumbers(root)
        self.session = session or requests.Session()
        self.image_session = session or requests.Session()
        self.cache = {}  # URL -> (checked_at, version, bytes); never exposed publicly.
        self.thumbnail_outcomes = {}
        self.stop = threading.Event()
        self.wake = threading.Event()
        self.thread = None
        self.image_thread = None
        self.image_jobs = queue.Queue(maxsize=1)
        self.fallback = placeholder()
        self.fallback_version = hashlib.sha256(self.fallback).hexdigest()[:16]
        self.connection_identity = None

    @staticmethod
    def origin(url):
        p = urlsplit(url)
        return p.scheme.lower(), p.hostname, p.port or (443 if p.scheme == 'https' else 80)

    def thumbnail(self, url, ha):
        if not url:
            return self.fallback_version, self.fallback
        url = urljoin(ha['url'].rstrip('/') + '/', url)
        cached = self.cache.get(url)
        if cached and self.clock() - cached[0] < 86400:
            return cached[1:]
        try:
            target = url
            for _ in range(4):
                parsed = urlsplit(target)
                if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
                    raise ValueError('Invalid plant image')
                headers = {'Authorization': 'Bearer ' + ha.get('token', '')} if self.origin(target) == self.origin(ha['url']) else {}
                with self.image_session.get(target, headers=headers, timeout=(3, 5), allow_redirects=False, stream=True) as response:
                    if response.status_code in (301, 302, 303, 307, 308):
                        target = urljoin(target, response.headers['Location'])
                        continue
                    response.raise_for_status()
                    content = bytearray()
                    for chunk in response.iter_content(65536):
                        content.extend(chunk)
                        if len(content) > self.MAX_IMAGE_BYTES:
                            raise ValueError('Plant image too large')
                    with Image.open(io.BytesIO(content)) as image:
                        if image.width * image.height > 20_000_000:
                            raise ValueError('Plant image too large')
                        image = ImageOps.fit(image.convert('RGB'), (48, 48), Image.Resampling.LANCZOS)
                        out = io.BytesIO(); image.save(out, 'PNG')
                    data = out.getvalue()
                    version = hashlib.sha256(data).hexdigest()[:16]
                    break
            else:
                raise ValueError('Too many image redirects')
        except (requests.RequestException, OSError, ValueError, KeyError):
            self.thumbnail_outcomes[url] = 'failed'
            version, data = cached[1:] if cached else (self.fallback_version, self.fallback)
            # A short retry cooldown keeps broken image hosts from blocking every poll.
            self.cache[url] = (self.clock() - 86400 + 60, version, data)
            self.trim_cache()
            return version, data
        self.cache[url] = (self.clock(), version, data)
        self.thumbnail_outcomes[url] = 'ready'
        self.trim_cache()
        return version, data

    def trim_cache(self):
        while len(self.cache) > self.MAX_CACHE:
            key = next(iter(self.cache), None)
            if key is not None:
                self.cache.pop(key, None)
                self.thumbnail_outcomes.pop(key, None)

    def poll(self, download=True):
        started = time.perf_counter()
        ha = self.settings.snapshot()['connections']['home_assistant']
        identity = (ha['url'], ha.get('token'))
        if self.connection_identity is not None and identity != self.connection_identity:
            self.cache.clear()
            self.thumbnail_outcomes.clear()
            with self.state.lock:
                self.state.plants, self.state.images, self.state.last_success = [], {}, None
        self.connection_identity = identity
        with measure('plants.discovery_request'):
            response = self.session.get(ha['url'].rstrip('/') + '/api/states',
                                        headers={'Authorization': 'Bearer ' + ha.get('token', '')}, timeout=8, allow_redirects=False)
        if response.status_code != 200:
            raise ValueError('Plant discovery failed')
        states = response.json()
        if not isinstance(states, list) or any(not isinstance(s, dict) or not isinstance(s.get('entity_id'), str) or not isinstance(s.get('attributes'), dict) for s in states):
            raise ValueError('Invalid HA state response')
        plants = [s for s in states if s['entity_id'].startswith('plant.')]
        if len({p['entity_id'] for p in plants}) != len(plants):
            raise ValueError('Duplicate plant identities')
        numbers = self.numbers.assign(p['entity_id'] for p in plants)
        # Publish status before slow photos; plant controls and freshness remain independent.
        previous = {p['entity_id']: p for p in self.state.snapshot()['plants']}
        rows, images = [], {}
        for plant in plants:
            row = normalize(plant, numbers[plant['entity_id']])
            old_image = self.state.image(plant['entity_id'])
            row['thumbnail_version'] = previous.get(plant['entity_id'], {}).get('thumbnail_version') if old_image else self.fallback_version
            row['thumbnail_status'] = previous.get(plant['entity_id'], {}).get('thumbnail_status', 'pending') if old_image else 'pending'
            picture = plant['attributes'].get('entity_picture') or ''
            row['thumbnail_request'] = hashlib.sha256(picture.encode()).hexdigest()[:16]
            if row['thumbnail_request'] != previous.get(plant['entity_id'], {}).get('thumbnail_request'):
                row['thumbnail_status'] = 'pending'
            images[row['thumbnail_version']] = old_image or self.fallback
            rows.append(row)
        rows.sort(key=lambda p: p['number'])
        success = self.clock()
        self.state.publish(rows, images, success)
        elapsed('plants.discovery_to_status_ready', started, plants=len(rows))
        by_entity = {s['entity_id']: s for s in plants}
        if not download:
            try:
                self.image_jobs.get_nowait()
            except queue.Empty:
                pass
            self.image_jobs.put_nowait((rows, by_entity, ha, success))
            return rows
        self.download_photos(rows, by_entity, ha, success)
        return rows

    def download_photos(self, rows, by_entity, ha, success):
        for row in rows:
            displays = self.settings.snapshot().get('displays')
            if displays is not None and not any(display_feature_enabled(d, 'plants') for d in displays):
                return
            if self.stop.is_set():
                break
            picture = by_entity[row['entity_id']]['attributes'].get('entity_picture')
            url = urljoin(ha['url'].rstrip('/') + '/', picture) if picture else None
            cached = self.cache.get(url)
            cache_hit = bool(cached and self.clock() - cached[0] < 86400)
            if cache_hit or not picture:
                version, data = self.thumbnail(picture, ha)
            else:
                with measure('plant.thumbnail_download_resize', plant=row['entity_id'], cached=False):
                    version, data = self.thumbnail(picture, ha)
            with self.state.lock:
                if self.state.last_success != success:
                    break  # A newer complete snapshot superseded this pending photo batch.
                for current in self.state.plants:
                    if current['entity_id'] == row['entity_id']:
                        current['thumbnail_version'] = version
                        current['thumbnail_status'] = 'placeholder' if not picture else self.thumbnail_outcomes.get(url, 'failed' if version == self.fallback_version else 'ready')
                        self.state.images[version] = data
                used = {p['thumbnail_version'] for p in self.state.plants}
                self.state.images = {key: value for key, value in self.state.images.items() if key in used}

    def _photos(self):
        while not self.stop.is_set():
            try:
                job = self.image_jobs.get(timeout=0.2)
            except queue.Empty:
                continue
            try:
                if any(display_feature_enabled(d, 'plants') for d in self.settings.snapshot()['displays']):
                    self.download_photos(*job)
            except (requests.RequestException, OSError, ValueError, TypeError):
                pass

    def preferences(self):
        settings = self.settings.snapshot().get('plants', {})
        with self.state.lock:
            self.state.stale_seconds = settings.get('stale_seconds', 600)
        return settings

    def refresh_settings(self):
        self.preferences()
        self.wake.set()

    def poll_cycle(self):
        preferences = self.preferences()
        try:
            self.poll(download=False)
        except (requests.RequestException, OSError, ValueError, TypeError):
            return preferences.get('retry_seconds', 10)
        return preferences.get('poll_seconds', self.INTERVAL)

    def _run(self):
        while not self.stop.is_set():
            self.wake.clear()
            if not any(display_feature_enabled(d, 'plants') for d in self.settings.snapshot()['displays']):
                self.wake.wait(1)
                continue
            started = time.monotonic()
            interval = self.poll_cycle()
            self.wake.wait(max(0, started + interval - time.monotonic()))

    def start(self):
        self.image_thread = threading.Thread(target=self._photos, daemon=True, name='watercan-photos')
        self.image_thread.start()
        self.thread = threading.Thread(target=self._run, daemon=True, name='watercan-discovery')
        self.thread.start()

    def close(self):
        self.stop.set()
        self.wake.set()
        if self.thread:
            self.thread.join()
        if self.image_thread:
            self.image_thread.join()
        self.session.close()
        if self.image_session is not self.session:
            self.image_session.close()


def make_pages(width, height, weather=False):
    """Ten reusable native rows; photos are the only bitmap UI elements."""
    pages = [{'page': 3, 'id': 0, 'bg_color': '#08090b'},
             {'page': 3, 'id': 3, 'obj': 'obj', 'x': 0, 'y': 0, 'w': width, 'h': height, 'bg_opa': 0, 'border_width': 0, 'click': 1},
             {'page': 3, 'id': 1, 'obj': 'label', 'x': 12, 'y': 8, 'w': width-24, 'h': 32,
              'text': 'Watercan', 'text_font': 24, 'text_color': '#ffffff'},
             {'page': 3, 'id': 2, 'obj': 'label', 'x': 12, 'y': 40, 'w': width-24, 'h': 28,
              'text': 'Connecting to Home Assistant', 'text_font': 14, 'text_color': '#a6adb6'}]
    columns = 2 if width > height else 1
    rows = 5 if columns == 2 else 10
    row_height = min(64, (height - 144) // rows)
    col_width = (width-24) // columns
    for i in range(10):
        x = 12 + (i // rows) * col_width
        y = 72 + (i % rows) * row_height
        name_width = max(60, (col_width-92)//2)
        objects = [(0, 'img', x, 48, ''), (1, 'label', x+56, 28, ''),
                   (2, 'label', x+88, name_width, ''),
                   (3, 'label', x+88+name_width, col_width-92-name_width, '')]
        for offset, obj, left, span, text in objects:
            item = {'page': 3, 'id': 10+i*4+offset, 'obj': obj, 'x': left, 'y': y,
                    'w': span, 'h': 48, 'hidden': True}
            if obj == 'img': item['src'] = ''
            else: item.update(text=text, text_font=16, text_color='#ffffff', long_mode='loop' if offset == 3 else 'dots')
            pages.append(item)
    for item in pages:
        if item.get('obj') in ('label', 'img'):
            item['click'] = 1
    pages.extend(menu_objects(3, width, height, weather=weather))
    return style_pages(pages)
