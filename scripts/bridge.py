"""Portrait openHASP prototype. Reads HA; publishes only to its own MQTT node.

No HA services, configuration saves, discovery announcements or player actions.
Credentials are read from the existing share and never printed.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import io
import json
import os
from pathlib import Path
import queue
import re
import subprocess
import threading
import time
from urllib.parse import urljoin, urlparse

import paho.mqtt.client as mqtt
from PIL import Image, ImageOps
import requests

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / '.local/runtime'

def fit_artwork(image, size):
    image = ImageOps.exif_transpose(image).convert('RGB')
    fitted = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
    canvas = Image.new('RGB', size, '#08090b')
    canvas.paste(fitted, ((size[0]-fitted.width)//2, (size[1]-fitted.height)//2))
    return canvas

def esp_scale_layout(image_size, canvas_size):
    """Return openHASP geometry for a centred, aspect-preserving LVGL image zoom."""
    source_w, source_h = image_size
    canvas_w, canvas_h = canvas_size
    scale = min(canvas_w / source_w, canvas_h / source_h)
    return {
        'x': (canvas_w - source_w) // 2,
        'y': (canvas_h - source_h) // 2,
        'w': source_w,
        'h': source_h,
        'zoom': max(1, round(256 * scale)),
    }

def panel_text(value):
    """Use separators supported by the panel font instead of bullets."""
    return re.sub(r'\s*[·•]\s*', ' - ', str(value or ''))

def progress_text(stream):
    duration, position = stream.get('duration'), stream.get('position')
    if not isinstance(duration, (int, float)) or duration <= 0 or not isinstance(position, (int, float)):
        return ''
    def clock(value):
        value = max(0, int(value)); return f'{value//60}:{value%60:02d}'
    return f'{clock(position)} / {clock(duration)}'

def read_credentials(cfg):
    share = Path(cfg['ha_config_root'])
    text = (share / 'www/config.js').read_text(encoding='utf-8')
    token = re.search(r"const HA_TOKEN\s*=\s*['\"]([^'\"]+)['\"]", text)
    if not token:
        raise RuntimeError('HA token was not found in the existing dashboard configuration')
    entries = json.loads((share / '.storage/core.config_entries').read_text(encoding='utf-8'))['data']['entries']
    creds = next(e['data'] for e in entries if e['domain'] == 'mqtt' and not e.get('disabled_by'))
    return token.group(1), creds['username'], creds['password']

def make_pages(cfg):
    w, h = cfg['width'], cfg['height']
    return [
        {'page':1, 'id':0, 'bg_color':'#08090b'},
        # Artwork is the tap target that reveals controls. The black cover stays
        # non-touchable while a poster is being drawn.
        {'page':1, 'id':1, 'obj':'img', 'x':0, 'y':0, 'w':w, 'h':h, 'src':'L:/idle.png', 'click':1},
        # The black cover must never receive touches: a transparent LVGL object
        # otherwise sits above the artwork and blocks the tap that reveals controls.
        {'page':1, 'id':2, 'obj':'obj', 'x':0, 'y':0, 'w':w, 'h':h, 'bg_color':'#08090b', 'bg_opa':0, 'border_width':0, 'radius':0, 'click':0},
        {'page':1, 'id':10, 'obj':'label', 'x':20, 'y':24, 'w':w-40, 'h':95, 'text':'Connecting to Home Assistant', 'text_font':24, 'text_color':'#ffffff', 'bg_color':'#08090b', 'bg_opa':220},
        {'page':1, 'id':11, 'obj':'label', 'x':20, 'y':h-160, 'w':w-40, 'h':65, 'text':'', 'text_font':18, 'text_color':'#ffffff', 'bg_color':'#08090b', 'bg_opa':220},
        {'page':1, 'id':16, 'obj':'label', 'x':20, 'y':h-210, 'w':w-40, 'h':32, 'text':'', 'text_font':16, 'text_color':'#ffffff', 'bg_opa':0},
        {'page':1, 'id':12, 'obj':'btn', 'x':20, 'y':h-75, 'w':(w-100)//4, 'h':52, 'text':'Next', 'text_font':16, 'bg_color':'#20242b', 'bg_grad_color':'#20242b', 'border_width':0, 'radius':8},
        {'page':1, 'id':13, 'obj':'btn', 'x':30+(w-100)//4, 'y':h-75, 'w':(w-100)//4, 'h':52, 'text':'Auto', 'text_font':16, 'bg_color':'#20242b', 'bg_grad_color':'#20242b', 'border_width':0, 'radius':8},
        {'page':1, 'id':14, 'obj':'btn', 'x':40+2*(w-100)//4, 'y':h-75, 'w':(w-100)//4, 'h':52, 'text':'Sources', 'text_font':16, 'bg_color':'#20242b', 'bg_grad_color':'#20242b', 'border_width':0, 'radius':8},
        {'page':1, 'id':15, 'obj':'btn', 'x':50+3*(w-100)//4, 'y':h-75, 'w':(w-100)//4, 'h':52, 'text':'Settings', 'text_font':16, 'bg_color':'#20242b', 'bg_grad_color':'#20242b', 'border_width':0, 'radius':8},
        {'page':2, 'id':0, 'bg_color':'#08090b'},
        {'page':2, 'id':20, 'obj':'label', 'x':20, 'y':28, 'w':w-40, 'h':60, 'text':'Display settings', 'text_font':24, 'text_color':'#ffffff'},
        {'page':2, 'id':21, 'obj':'btn', 'x':20, 'y':120, 'w':w-40, 'h':64, 'text':'Portrait', 'text_font':22, 'bg_color':'#20242b', 'bg_grad_color':'#20242b', 'border_width':0, 'radius':8},
        {'page':2, 'id':22, 'obj':'btn', 'x':20, 'y':205, 'w':w-40, 'h':64, 'text':'Landscape', 'text_font':22, 'bg_color':'#20242b', 'bg_grad_color':'#20242b', 'border_width':0, 'radius':8},
        {'page':2, 'id':23, 'obj':'btn', 'x':20, 'y':h-75, 'w':w-40, 'h':52, 'text':'Back', 'text_font':18, 'bg_color':'#20242b', 'bg_grad_color':'#20242b', 'border_width':0, 'radius':8},
        {'page':3, 'id':0, 'bg_color':'#08090b'}, {'page':3, 'id':30, 'obj':'label', 'x':20, 'y':28, 'w':w-40, 'h':60, 'text':'Select source', 'text_font':24, 'text_color':'#ffffff'},
        {'page':3, 'id':31, 'obj':'btn', 'x':20, 'y':120, 'w':w-40, 'h':62, 'text':'', 'text_font':18}, {'page':3, 'id':32, 'obj':'btn', 'x':20, 'y':202, 'w':w-40, 'h':62, 'text':'', 'text_font':18}, {'page':3, 'id':33, 'obj':'btn', 'x':20, 'y':284, 'w':w-40, 'h':62, 'text':'', 'text_font':18},
        {'page':3, 'id':34, 'obj':'btn', 'x':20, 'y':h-75, 'w':w-40, 'h':52, 'text':'Back', 'text_font':18}
    ]

def prepare(cfg, username, password):
    RUNTIME.mkdir(parents=True, exist_ok=True)
    Image.new('RGB', (cfg['width'],cfg['height']), '#08090b').save(RUNTIME/'idle.png')
    (RUNTIME/'pages.jsonl').write_text('\n'.join(json.dumps(p) for p in make_pages(cfg))+'\n', encoding='utf-8')
    device = {'mqtt':{'name':cfg['node'], 'group':'nowplaying_prototype', 'host':cfg['broker'], 'port':cfg['broker_port'], 'user':username, 'pass':password},
              'hasp':{'startpage':1, 'pages':'/pages.jsonl'}, 'debug':{'level':0}}
    (RUNTIME/'config.json').write_text(json.dumps(device), encoding='utf-8')

class Bridge:
    def __init__(self, cfg, token, username, password, client_suffix='_bridge', device_url=None):
        self.cfg, self.token = cfg, token
        self.base = f"hasp/{cfg['node']}"
        self.events = queue.Queue()
        self.connected = threading.Event()
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=cfg['node']+client_suffix)
        self.client.username_pw_set(username,password)
        self.client.on_connect = self.on_connect
        self.client.on_disconnect = lambda *args: self.connected.clear()
        self.client.on_message = lambda c,u,m: self.events.put((m.topic,m.payload.decode('utf-8',errors='replace')))
        self.session = requests.Session()
        self.model = subprocess.Popen(['node',str(ROOT/'scripts/media-model.mjs'), cfg['ha_config_root']],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,encoding='utf-8',creationflags=subprocess.CREATE_NO_WINDOW)
        self.streams, self.selected = [], None
        self.auto, self.overlay = True, True
        self.deadline = time.monotonic()+cfg['source_rotation_seconds']
        self.overlay_until = time.monotonic()+cfg['overlay_seconds']
        self.image_key = None
        self.image_slot = 0
        self.image_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='artwork')
        self.artwork_future = None; self.pending_key = None
        self.last_ha_success = time.monotonic(); self.stale = False
        self.last_error = None
        self.device_url = device_url.rstrip('/') if device_url else None

    def orientation_profiles(self):
        return self.cfg.get('orientations', {
            'portrait': {'rotate': 1, 'width': 480, 'height': 800},
            'landscape': {'rotate': 0, 'width': 800, 'height': 480}
        })

    def active_orientation(self):
        return next((name for name, profile in self.orientation_profiles().items()
                     if profile['width'] == self.cfg['width'] and profile['height'] == self.cfg['height']), 'portrait')

    def apply_orientation_profile(self, name):
        profile = self.orientation_profiles()[name]
        self.cfg['width'], self.cfg['height'] = profile['width'], profile['height']

    def deploy_layout(self):
        RUNTIME.mkdir(parents=True, exist_ok=True)
        Image.new('RGB', (self.cfg['width'], self.cfg['height']), '#08090b').save(RUNTIME/'idle.png')
        (RUNTIME/'pages.jsonl').write_text('\n'.join(json.dumps(p) for p in make_pages(self.cfg))+'\n', encoding='utf-8')
        self.upload_device_file('idle.png', RUNTIME/'idle.png')
        self.upload_device_file('pages.jsonl', RUNTIME/'pages.jsonl', 'application/json')

    def set_orientation(self, name):
        if not self.device_url:
            raise RuntimeError('Orientation controls require a physical display')
        profile = self.orientation_profiles()[name]
        self.apply_orientation_profile(name)
        self.deploy_layout()
        response = self.session.post(self.device_url+'/api/config/gui/', json={'rotate': profile['rotate']}, timeout=10)
        response.raise_for_status()
        # The synchronous openHASP API persists accepted configuration updates.
        # This firmware does not expose the asynchronous /saveConfig endpoint.
        actual = self.session.get(self.device_url+'/api/config/gui/', timeout=10).json().get('rotate')
        if actual != profile['rotate']:
            raise RuntimeError('Display did not save the selected orientation')
        self.command('reboot', '')
        # MQTT remains connected to the broker while only the panel reboots.
        # Wait for its HTTP API instead of clearing the broker connection flag.
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            try:
                actual = self.session.get(self.device_url+'/api/config/gui/', timeout=5).json().get('rotate')
                if actual == profile['rotate']:
                    return
            except requests.RequestException:
                pass
            time.sleep(1)
        raise RuntimeError('Display did not return after orientation change')

    def sync_orientation(self):
        if not self.device_url:
            return
        rotate = self.session.get(self.device_url+'/api/config/gui/', timeout=10).json().get('rotate')
        for name, profile in self.orientation_profiles().items():
            if profile['rotate'] == rotate:
                self.apply_orientation_profile(name)
                return
        raise RuntimeError(f'Display rotation {rotate} has no configured orientation profile')

    def on_connect(self, client, userdata, flags, reason, properties):
        if reason == 0:
            # Button events (p1b12 etc.) are published alongside state,
            # rather than beneath state/.  Subscribe to this display only.
            client.subscribe(self.base+'/#')
            self.connected.set()
            self.events.put(('refresh',''))

    def command(self, topic, value):
        self.client.publish(self.base+'/command/'+topic, str(value), qos=1, retain=False)

    def prop(self, obj, key, value):
        self.command('jsonl',json.dumps({'page':1,'id':obj,key:value},ensure_ascii=False))

    def transition_to(self, source):
        transition = self.cfg.get('transition', {})
        if transition.get('mode') != 'black_swap':
            self.prop(2, 'bg_opa', 0)
            self.prop(1, 'src', source)
            return
        self.prop(2, 'bg_opa', 255)
        # Let LVGL paint the cover before asking the ESP32 to decode the image.
        time.sleep(transition.get('cover_ms', 100) / 1000)
        self.prop(1, 'src', source)
        time.sleep(transition.get('settle_ms', 850) / 1000)
        self.prop(2, 'bg_opa', 0)

    def upload_device_file(self, name, path, content_type='image/png'):
        """Place a runtime asset in openHASP's local filesystem when using hardware."""
        if not self.device_url:
            return
        with path.open('rb') as content:
            response = self.session.post(self.device_url+'/edit', files={'file': (name, content, content_type)}, timeout=20)
        response.raise_for_status()
        if response.text.strip() != 'Upload OK':
            raise RuntimeError('Display rejected asset upload')

    def show_overlay(self, show):
        self.overlay = show
        for obj in [10,11,12,13,14,15,16]: self.prop(obj,'hidden',not show)
        if show: self.overlay_until = time.monotonic()+self.cfg['overlay_seconds']

    def fetch_streams(self):
        response = self.session.get(self.cfg['ha_url']+'/api/states',headers={'Authorization':'Bearer '+self.token},timeout=8)
        response.raise_for_status()
        self.model.stdin.write(json.dumps(response.json())+'\n')
        self.model.stdin.flush()
        result = json.loads(self.model.stdout.readline())
        if not isinstance(result,list): raise RuntimeError('Media selection failed')
        return result

    def fetch_image(self, stream, session=None):
        session = session or self.session
        for candidate in dict.fromkeys([stream.get('image'),stream.get('fallback')]):
            if not candidate: continue
            url = urljoin(self.cfg['ha_url'],candidate)
            headers = {'Authorization':'Bearer '+self.token} if urlparse(url).netloc == urlparse(self.cfg['ha_url']).netloc else {}
            try:
                r = session.get(url,headers=headers,timeout=8)
                r.raise_for_status()
                image = ImageOps.exif_transpose(Image.open(io.BytesIO(r.content)))
                return image, r.content, r.headers.get('Content-Type','image/png').split(';',1)[0]
            except (requests.RequestException,OSError,ValueError):
                continue
        return None, None, None

    def load_image(self, stream):
        image, _, _ = self.fetch_image(stream)
        return fit_artwork(image,(self.cfg['width'],self.cfg['height'])) if image else None

    def prepare_artwork(self, stream, size):
        with requests.Session() as session:
            image, _, _ = self.fetch_image(stream, session)
        return fit_artwork(image, size) if image else None

    def start_artwork(self, key, stream):
        self.pending_key = key
        self.artwork_future = self.image_executor.submit(self.prepare_artwork, dict(stream), (self.cfg['width'], self.cfg['height']))

    def finish_artwork(self):
        if not self.artwork_future or not self.artwork_future.done(): return
        future, key = self.artwork_future, self.pending_key
        self.artwork_future = None; self.pending_key = None
        try: artwork = future.result()
        except (requests.RequestException, OSError, ValueError): artwork = None
        stream = next((s for s in self.streams if (s['id'],s.get('contentKey'),s.get('image')) == key), None)
        if not artwork or not stream: self.image_key = None; return
        self.image_slot = (self.image_slot+1)%2; name = f'art{self.image_slot}.png'
        temp = RUNTIME/(f'{name}.{os.getpid()}.tmp'); artwork.save(temp,format='PNG'); os.replace(temp,RUNTIME/name)
        self.upload_device_file(name, RUNTIME/name); self.transition_to('L:/'+name); self.image_key = key

    def show_sources(self):
        for index in range(3):
            source = self.streams[index] if index < len(self.streams) else None
            self.command('jsonl', json.dumps({'page':3,'id':31+index,'text':panel_text(source['label']) if source else '', 'hidden':source is None}))
        self.command('page',3)

    def select_source(self, index):
        if index < len(self.streams): self.selected = self.streams[index]['id']; self.render(); self.command('page',1)

    def screenshot(self):
        response = self.session.get(self.device_url+'/screenshot?q=0', timeout=15)
        response.raise_for_status()
        if response.headers.get('Content-Type') != 'image/bmp':
            raise RuntimeError('Display did not return a screenshot')
        return response.content

    def reset_image_widget(self):
        for key, value in {'x':0, 'y':0, 'w':self.cfg['width'], 'h':self.cfg['height'], 'zoom':256}.items():
            self.prop(1, key, value)

    def wait_for_panel_change(self, before, command_started):
        """Poll screenshots until their pixels differ from the pre-command image."""
        before_hash = hashlib.sha256(before).digest()
        deadline = time.monotonic() + 20
        while time.monotonic() < deadline:
            shot = self.screenshot()
            if hashlib.sha256(shot).digest() != before_hash:
                return shot, time.monotonic() - command_started
            time.sleep(.2)
        raise RuntimeError('Panel screenshot did not change within 20 seconds')

    def benchmark_scaling(self):
        if not self.device_url:
            raise RuntimeError('--benchmark-scaling requires --device')
        self.client.connect(self.cfg['broker'],self.cfg['broker_port'],60)
        self.client.loop_start()
        try:
            if not self.connected.wait(10):
                raise RuntimeError('MQTT authentication did not complete')
            streams = self.fetch_streams()
            if not streams:
                raise RuntimeError('No active media source is available for the scaling benchmark')
            stream = streams[0]
            started = time.monotonic()
            image, raw, content_type = self.fetch_image(stream)
            download_seconds = time.monotonic() - started
            if image is None:
                raise RuntimeError('The active media source has no downloadable artwork')
            extension = {'image/jpeg':'jpg', 'image/png':'png', 'image/webp':'webp'}.get(content_type, 'img')
            results = {'source_size': list(image.size), 'download_seconds': download_seconds, 'runs': []}
            for mode in ('pc_resize', 'esp_scale'):
                for run in range(1, 4):
                    # Establish the same known black frame before every identical-poster run.
                    # Otherwise a repeated poster can have identical screenshot pixels.
                    self.reset_image_widget()
                    self.prop(1, 'src', 'L:/idle.png')
                    time.sleep(.5)
                    before = self.screenshot()
                    (RUNTIME/f'benchmark-{mode}-{run}-before.bmp').write_bytes(before)
                    run_started = time.monotonic()
                    if mode == 'pc_resize':
                        prepare_started = time.monotonic()
                        output = fit_artwork(image, (self.cfg['width'], self.cfg['height']))
                        prepared_seconds = time.monotonic() - prepare_started
                        name = f'benchmark-pc-{run}.png'
                        path = RUNTIME/name
                        output.save(path, format='PNG')
                        upload_started = time.monotonic()
                        self.upload_device_file(name, path)
                        upload_seconds = time.monotonic() - upload_started
                        self.reset_image_widget()
                    else:
                        prepared_seconds = 0.0
                        name = f'benchmark-esp-{run}.{extension}'
                        path = RUNTIME/name
                        path.write_bytes(raw)
                        upload_started = time.monotonic()
                        self.upload_device_file(name, path, content_type)
                        upload_seconds = time.monotonic() - upload_started
                        for key, value in esp_scale_layout(image.size, (self.cfg['width'], self.cfg['height'])).items():
                            self.prop(1, key, value)
                    command_started = time.monotonic()
                    self.prop(1, 'src', 'L:/'+name)
                    mqtt_seconds = time.monotonic() - command_started
                    row = {
                        'mode': mode, 'run': run, 'bytes': path.stat().st_size,
                        'prepare_seconds': prepared_seconds, 'upload_seconds': upload_seconds,
                        'mqtt_seconds': mqtt_seconds,
                    }
                    try:
                        shot, panel_seconds = self.wait_for_panel_change(before, command_started)
                        screenshot_path = RUNTIME/f'benchmark-{mode}-{run}.bmp'
                        screenshot_path.write_bytes(shot)
                        row.update({'success': True, 'panel_seconds': panel_seconds,
                                    'total_seconds': time.monotonic() - run_started,
                                    'screenshot': str(screenshot_path.relative_to(ROOT))})
                    except RuntimeError as error:
                        row.update({'success': False, 'panel_seconds': None,
                                    'total_seconds': time.monotonic() - run_started,
                                    'error': str(error),
                                    'screenshot': str((RUNTIME/f'benchmark-{mode}-{run}-before.bmp').relative_to(ROOT))})
                    results['runs'].append(row)
            for mode in ('pc_resize', 'esp_scale'):
                mode_runs = [row for row in results['runs'] if row['mode'] == mode]
                times = sorted(row['total_seconds'] for row in mode_runs if row['success'])
                results[mode] = {'successes': len(times),
                                 'median_total_seconds': times[len(times)//2] if times else None,
                                 'median_bytes': sorted(row['bytes'] for row in mode_runs)[1]}
            (RUNTIME/'scaling-benchmark.json').write_text(json.dumps(results, indent=2), encoding='utf-8')
            return results
        finally:
            self.reset_image_widget()
            self.prop(1, 'src', 'L:/art0.png')
            self.client.disconnect()
            self.client.loop_stop()

    def render(self, force=False):
        stream = next((s for s in self.streams if s['id']==self.selected), None)
        if stream is None:
            self.selected = self.streams[0]['id'] if self.streams else None
            stream = self.streams[0] if self.streams else None
        key = (stream['id'],stream.get('contentKey'),stream.get('image')) if stream else None
        if stream and (force or key != self.image_key) and key != self.pending_key:
            self.start_artwork(key, stream)
        elif not stream and key != self.image_key:
            self.image_key = key; self.transition_to('L:/idle.png')
        if stream:
            self.prop(10,'text',panel_text(stream['title']))
            self.prop(11,'text',panel_text(stream['label'])+' - '+panel_text(stream['state'])+'\n'+panel_text(stream.get('subtitle','')))
            self.prop(16,'text',progress_text(stream))
        else:
            self.prop(10,'text','Nothing playing')
            self.prop(11,'text','Waiting for an active media source')
            self.prop(16,'text','')
            self.show_overlay(True)
        self.prop(13,'text','Auto: on' if self.auto else 'Auto: off')
        status = {'updated':time.time(), 'active_sources':len(self.streams), 'auto':self.auto, 'overlay':self.overlay, 'artwork_loading':self.artwork_future is not None, 'stale':self.stale, 'mqtt_connected':self.connected.is_set()}
        (RUNTIME/'status.json').write_text(json.dumps(status),encoding='utf-8')

    def next_source(self):
        ids = [s['id'] for s in self.streams]
        if ids: self.selected = ids[(ids.index(self.selected)+1)%len(ids)] if self.selected in ids else ids[0]
        self.deadline = time.monotonic()+self.cfg['source_rotation_seconds']
        self.render()

    def run(self):
        self.client.connect(self.cfg['broker'],self.cfg['broker_port'],60)
        self.client.loop_start()
        if not self.connected.wait(10): raise RuntimeError('MQTT authentication did not complete')
        self.sync_orientation()
        print('MQTT connected; portrait bridge running (read-only HA).',flush=True)
        next_poll = 0
        try:
            while True:
                now = time.monotonic()
                while not self.events.empty():
                    topic,payload = self.events.get()
                    try:
                        if topic=='refresh' or (topic.endswith('/LWT') and payload.lower()=='online'):
                            self.image_key = None
                            self.render(force=True)
                            self.show_overlay(True)
                        elif topic.endswith(('/p1b1','/p1b2','/p1b12','/p1b13','/p1b14','/p1b15','/p2b21','/p2b22','/p2b23','/p3b31','/p3b32','/p3b33','/p3b34')):
                            try: event = json.loads(payload).get('event')
                            except ValueError: continue
                            if event not in ('up','release'): continue
                            if topic.endswith('/p1b12'): self.next_source()
                            if topic.endswith('/p1b13'): self.auto = not self.auto; self.render()
                            if topic.endswith('/p1b14'): self.show_sources()
                            if topic.endswith('/p1b15'): self.command('page', 2)
                            if topic.endswith('/p3b31'): self.select_source(0)
                            if topic.endswith('/p3b32'): self.select_source(1)
                            if topic.endswith('/p3b33'): self.select_source(2)
                            if topic.endswith('/p3b34'): self.command('page', 1)
                            if topic.endswith('/p2b21'):
                                try: self.set_orientation('portrait')
                                except (requests.RequestException, RuntimeError) as error: print(f'Portrait change failed: {error}', flush=True)
                            if topic.endswith('/p2b22'):
                                try: self.set_orientation('landscape')
                                except (requests.RequestException, RuntimeError) as error: print(f'Landscape change failed: {error}', flush=True)
                            if topic.endswith('/p2b23'): self.command('page', 1)
                            self.show_overlay(True)
                    except (requests.RequestException, RuntimeError, OSError) as error:
                        self.image_key = None
                        print(f'Display reconnect in progress; deferred panel event: {error}', flush=True)
                if now >= next_poll and self.connected.is_set():
                    try:
                        self.streams = self.fetch_streams()
                        self.last_ha_success = time.monotonic(); self.stale = False
                        self.render(force=self.last_error is not None)
                        if self.last_error: print('Home Assistant reconnected.',flush=True)
                        self.last_error = None
                    except (requests.RequestException,RuntimeError,ValueError,OSError):
                        self.streams, self.selected, self.image_key = [], None, None
                        self.transition_to('L:/idle.png')
                        self.prop(10,'text','Home Assistant unavailable')
                        self.prop(11,'text','Reconnecting…')
                        self.show_overlay(True)
                        if not self.last_error: print('Home Assistant unavailable; retrying.',flush=True)
                        self.last_error = True
                    next_poll = time.monotonic()+self.cfg['poll_seconds']
                self.finish_artwork()
                if time.monotonic()-self.last_ha_success >= self.cfg.get('stale_data_seconds',20) and not self.stale:
                    self.stale = True; self.prop(10,'text','Home Assistant unavailable'); self.prop(11,'text','Data is stale - reconnecting…'); self.show_overlay(True)
                if self.auto and now>=self.deadline and self.streams: self.next_source()
                if self.streams and self.overlay and now>=self.overlay_until: self.show_overlay(False)
                time.sleep(.1)
        finally:
            self.model.terminate()
            self.image_executor.shutdown(wait=False, cancel_futures=True)
            self.client.disconnect()
            self.client.loop_stop()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--prepare',action='store_true')
    parser.add_argument('--check',action='store_true')
    parser.add_argument('--device',action='store_true', help='Use config/device.json and upload artwork to openHASP hardware')
    parser.add_argument('--benchmark-scaling',action='store_true', help='Run three PC-resize and ESP32-scale poster timing comparisons')
    parser.add_argument('--test-black-swap',action='store_true', help='Run controlled art0/art1 black-cut transitions on a physical display')
    args = parser.parse_args()
    cfg = json.loads((ROOT/'config/prototype.json').read_text())
    device_url = None
    if args.device:
        device_cfg = json.loads((ROOT/'config/device.json').read_text())
        cfg.update({key: value for key, value in device_cfg.items() if key != 'device_url'})
        device_url = device_cfg['device_url']
    token,username,password = read_credentials(cfg)
    if args.prepare:
        prepare(cfg,username,password)
        print('Local portrait configuration prepared; credentials not printed.')
        return
    bridge = Bridge(cfg,token,username,password,'_check' if args.check else '_bridge',device_url)
    if args.benchmark_scaling:
        result = bridge.benchmark_scaling()
        print(json.dumps({'pc_resize': result['pc_resize'], 'esp_scale': result['esp_scale']}, indent=2))
        return
    if args.test_black_swap:
        if not device_url:
            raise RuntimeError('--test-black-swap requires --device')
        bridge.client.connect(cfg['broker'],cfg['broker_port'],60)
        bridge.client.loop_start()
        try:
            if not bridge.connected.wait(10): raise RuntimeError('MQTT authentication did not complete')
            for name in ('art0.png', 'art1.png', 'art0.png'):
                bridge.transition_to('L:/'+name)
                time.sleep(2)
        finally:
            bridge.client.disconnect()
            bridge.client.loop_stop()
            bridge.model.terminate()
        return
    if args.check:
        try:
            streams = bridge.fetch_streams()
            bridge.client.connect(cfg['broker'],cfg['broker_port'],60)
            bridge.client.loop_start()
            if not bridge.connected.wait(10): raise RuntimeError('MQTT authentication failed')
            print(f'PASS: authenticated HA read, media model ({len(streams)} active sources), MQTT authentication.')
        finally:
            bridge.client.disconnect()
            bridge.client.loop_stop()
            bridge.model.terminate()
        return
    if device_url:
        bridge.sync_orientation()
        prepare(cfg,username,password)
        bridge.upload_device_file('idle.png', RUNTIME/'idle.png')
        bridge.upload_device_file('pages.jsonl', RUNTIME/'pages.jsonl')
        print('Portrait device layout uploaded; reboot the display once to load pages.jsonl.', flush=True)
    bridge.run()

if __name__=='__main__': main()
