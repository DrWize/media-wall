"""Measure existing panel workloads, using private settings without printing secrets.

Run with the normal display worker stopped so render IDs cannot race. No playback
commands, artwork writes, settings changes or rotations are performed.
"""
import argparse
import io
import json
import queue
import statistics
import threading
import time
import uuid
from pathlib import Path

import paho.mqtt.client as mqtt
import requests
from PIL import Image


def profile(settings, samples, output):
    panel = next(d for d in settings['displays'] if d.get('type', 'esp32') == 'esp32')
    connection = settings['connections']['mqtt']
    prefix = 'hasp/' + panel['node']
    messages = queue.Queue()
    subscribed = threading.Event()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='panel-profile-' + uuid.uuid4().hex[:8])
    client.username_pw_set(connection.get('username'), connection.get('password'))
    client.on_connect = lambda c, u, f, r, p: c.subscribe(prefix + '/state/#', qos=1) if r == 0 else None
    client.on_subscribe = lambda *args: subscribed.set()

    def received(c, u, message):
        try:
            messages.put((message.topic.rsplit('/', 1)[-1], json.loads(message.payload), time.monotonic()))
        except (ValueError, UnicodeDecodeError):
            pass

    client.on_message = received
    client.connect(connection['host'], connection.get('port', 1883), 30)
    client.loop_start()
    session = requests.Session()
    base = panel['url'].rstrip('/')

    def info():
        response = session.get(base + '/api/info/', timeout=10)
        response.raise_for_status()
        value = response.json()
        return {key: value[key] for key in ('openHASP', 'Device Memory', 'LVGL Memory')}

    def command(name, value=''):
        client.publish(prefix + '/command/' + name, value, qos=1, retain=False).wait_for_publish(5)

    def wait_for(topic, predicate, timeout=30):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                key, value, stamp = messages.get(timeout=max(0.01, deadline - time.monotonic()))
            except queue.Empty:
                break
            if key == topic and predicate(value):
                return value, stamp
        raise RuntimeError('Panel diagnostic response timed out: ' + topic)

    def query(name):
        while not messages.empty():
            messages.get_nowait()
        started = time.monotonic()
        command(name)
        key, prop = name.split('.', 1)
        value, stamp = wait_for(key, lambda v: isinstance(v, dict) and prop in v, timeout=5)
        return value[prop], (stamp - started) * 1000

    report = {'samples_per_workload': samples, 'workloads': {}, 'physical_touch_measured': False,
              'boundaries': 'Image check includes a fresh SD header read and cache acquisition. Firmware marked cached_full_decode reuses decoded images; cache misses include PNG decompression and colour conversion. Older firmware independently decoded every image. Refresh ends at driver flush, not optical scanout. Free memory is sampled after open, not the transient allocation peak.'}
    original_page = None
    try:
        if not subscribed.wait(10):
            raise RuntimeError('MQTT subscription failed')
        report['before'] = info()
        original_page = report['before']['openHASP']['Active Page']
        media, _ = query('p1b1.src')
        if not str(media).startswith('S:/poster/'):
            raise RuntimeError('No displayed SD artwork to measure')
        workloads = [('media', 1, [media] if str(media).startswith('S:/poster/') else []), ('settings', 2, [])]
        if 'watercan' in panel.get('modules', []):
            photos = []
            for index in range(10):
                path, _ = query(f'p3b{10 + index * 4}.src')
                if str(path).startswith('S:/poster/'):
                    photos.append(path)
            if not photos:
                raise RuntimeError('Open Watercan through the display worker before measuring its images')
            workloads.append(('watercan', 3, list(dict.fromkeys(photos))))
        for name, page, images in workloads:
            command('page', str(page))
            rows = []
            for index in range(samples):
                _, control_ms = query('p2b21.text')
                operation = uuid.uuid4().hex
                started = time.monotonic()
                command('render_begin', json.dumps({'id': operation}))
                command('render_commit', json.dumps({'id': operation, 'page': page, 'images': images}))
                result, stamp = wait_for('render_complete', lambda v: isinstance(v, dict) and v.get('id') == operation)
                required = ('decode_us', 'refresh_us', 'internal_free_before', 'psram_free_before',
                            'internal_decode_free', 'psram_decode_free', 'internal_free_after', 'psram_free_after')
                if result.get('outcome') != 'ready' or any(key not in result for key in required):
                    raise RuntimeError('Panel lacks profiling firmware or workload failed')
                rows.append({**{key: result[key] for key in required}, 'decoded': result['decoded'],
                             'image_check': result.get('image_check', 'independent_full_decode'),
                             'command_readback_ms': round(control_ms, 3),
                             'render_roundtrip_ms': round((stamp - started) * 1000, 3)})
                if index == 0:
                    response = session.get(base + '/screenshot?q=0', timeout=(5, 25))
                    response.raise_for_status()
                    with Image.open(io.BytesIO(response.content)) as image:
                        image.convert('RGB').save(output.with_name(output.stem + '-' + name + '.png'))
                time.sleep(0.2)
            report['workloads'][name] = {'page': page, 'distinct_images': len(images), 'samples': rows,
                'median_decode_ms': round(statistics.median(r['decode_us'] for r in rows) / 1000, 3),
                'median_refresh_ms': round(statistics.median(r['refresh_us'] for r in rows) / 1000, 3),
                'median_command_readback_ms': round(statistics.median(r['command_readback_ms'] for r in rows), 3)}
            print(name + ' measured', flush=True)
    finally:
        if original_page is not None:
            command('page', str(original_page))
            report['restored_page'] = original_page
        try:
            report['after'] = info()
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(report, indent=2), encoding='utf-8')
        finally:
            client.disconnect()
            client.loop_stop()
            session.close()
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--settings', default='/data/settings.json')
    parser.add_argument('--samples', type=int, default=3, choices=range(1, 21))
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    profile(json.loads(Path(args.settings).read_text(encoding='utf-8')), args.samples, args.output)
