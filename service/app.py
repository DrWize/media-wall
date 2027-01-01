"""Serve Home Assistant media artwork to one or more openHASP displays.

Legacy environment credentials are imported into the persistent settings store on
first start. The web UI never returns stored secret values.
"""
from service.native_style import style_pages
from service.native_menu import menu_objects, rail_width
from service.panel_http import PanelSession
from service.orientation import PANEL_ORIENTATION_BUTTONS, add_inverted_profiles

from service.settings import display_feature_enabled
import argparse
from datetime import datetime, timezone
import hashlib
import io
import json
import os
import queue
import re
import secrets
import sqlite3
import threading
import time
import unicodedata
from pathlib import Path
from urllib.parse import urljoin, urlparse

import paho.mqtt.client as mqtt
from PIL import Image
import requests
import yaml
from service.timing import measure, elapsed, configure
from service.media import fit_artwork, select_source, playback_position, playback_card, is_tv_audio
from service.sd_storage import SDArtworkStore, SDStorageError
from service.providers import MetadataEnricher
from service.settings import SettingsStore
from service.state import LiveState
from service.media_worker import MediaWorker
from service.watercan import PlantWorker, make_pages as make_plant_pages
from service.watercan_panel import WatercanPanel
from service.weather import WeatherWorker
from service.idle_pages import IdlePages, make_pages as make_weather_pages
from service.menu_assets import MenuSDStore

def panel_text(value):
    text = unicodedata.normalize('NFC', str(value or ''))
    text = re.sub(r'\s+', ' ', text).strip()
    return re.sub(r'\s*[·•]\s*', ' - ', text).replace('…', '...')


def make_pages(width, height, watercan=False, weather=False):
    overlay_top = max(18, height - 166)
    title_height = 62
    overlay_x = 72
    overlay_width = width-overlay_x-20
    return style_pages([
        {'page':1, 'id':0, 'bg_color':'#08090b'},
        {'page':1, 'id':1, 'obj':'img', 'x':0, 'y':0, 'w':width, 'h':height, 'src':'', 'click':1},
        {'page':1, 'id':2, 'obj':'obj', 'x':0, 'y':0, 'w':width, 'h':height, 'bg_color':'#08090b', 'bg_opa':255, 'border_width':0, 'radius':0, 'click':1, 'hidden':True},
        {'page':1, 'id':10, 'obj':'label', 'x':overlay_x, 'y':overlay_top, 'w':overlay_width, 'h':title_height, 'text':'Connecting to Home Assistant', 'text_font':24, 'mode':'dots', 'text_color':'#ffffff', 'bg_color':'#08090b', 'bg_opa':220},
        {'page':1, 'id':11, 'obj':'label', 'x':overlay_x, 'y':overlay_top+title_height, 'w':overlay_width, 'h':48, 'text':'', 'text_font':18, 'mode':'dots', 'text_color':'#f1d7ac', 'bg_color':'#08090b', 'bg_opa':220},
        {'page':1, 'id':15, 'obj':'label', 'x':overlay_x, 'y':height-100, 'w':overlay_width, 'h':62, 'text':'', 'text_font':16, 'mode':'dots', 'text_color':'#ffffff', 'bg_color':'#08090b', 'bg_opa':220, 'hidden':True},
        {'page':1, 'id':16, 'obj':'label', 'x':overlay_x, 'y':height-50, 'w':overlay_width, 'h':25, 'text':'', 'text_font':15, 'mode':'dots', 'text_color':'#d6dce5', 'bg_color':'#08090b', 'bg_opa':220},
        {'page':1, 'id':17, 'obj':'label', 'x':overlay_x, 'y':height-50, 'w':overlay_width, 'h':25, 'text':'', 'text_font':14, 'mode':'dots', 'text_color':'#d6dce5', 'bg_color':'#08090b', 'bg_opa':220},
    ] + menu_objects(1, width, height, watercan, weather) + [
        {'page':2, 'id':0, 'bg_color':'#08090b'},
        {'page':2, 'id':20, 'obj':'label', 'x':rail_width(width)+12, 'y':28, 'w':width-rail_width(width)-24, 'h':60, 'text':'Display settings', 'text_font':24, 'text_color':'#ffffff'},
        {'page':2, 'id':21, 'obj':'btn', 'x':12, 'y':20, 'w':rail_width(width)-24, 'h':50, 'text':'Portrait', 'text_font':18},
        {'page':2, 'id':22, 'obj':'btn', 'x':12, 'y':80, 'w':rail_width(width)-24, 'h':50, 'text':'Landscape', 'text_font':18},
        {'page':2, 'id':24, 'obj':'btn', 'x':12, 'y':140, 'w':rail_width(width)-24, 'h':50, 'text':'Portrait inverted', 'text_font':16},
        {'page':2, 'id':25, 'obj':'btn', 'x':12, 'y':200, 'w':rail_width(width)-24, 'h':50, 'text':'Landscape inverted', 'text_font':16},
        {'page':2, 'id':23, 'obj':'btn', 'x':12, 'y':height-70, 'w':rail_width(width)-24, 'h':50, 'text':'Back', 'text_font':18}
    ])


def environment(config, key):
    direct_key = key.removesuffix('_env')
    if direct_key in config:
        if config.get(direct_key):
            return config[direct_key]
        raise RuntimeError(f'{direct_key} is required')
    name = config.get(key)
    if not name:
        raise RuntimeError(f'{direct_key} is required')
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f'Environment variable {name} is required')
    return value


def load_config(path):
    config = yaml.safe_load(Path(path).read_text(encoding='utf-8'))
    for required in ('home_assistant', 'mqtt', 'media', 'displays'):
        if required not in config:
            raise RuntimeError(f'Missing configuration section: {required}')
    if not isinstance(config, dict) or not config['displays'] or not config['media'].get('sources'):
        raise RuntimeError('At least one display and one media source are required')
    for source in config['media']['sources']:
        priority = source.get('artwork_priority', 'tmdb_first')
        if priority not in ('tmdb_first', 'plex_first'):
            raise RuntimeError(f"Invalid artwork_priority for {source.get('id', 'source')}: {priority}")
        music_priority = source.get('music_artwork_priority', 'album_first')
        if music_priority not in ('album_first', 'track_first'):
            raise RuntimeError(f"Invalid music_artwork_priority for {source.get('id', 'source')}: {music_priority}")
    for display in config['displays']:
        profiles = display.get('orientations', {})
        if not profiles or not {'portrait', 'landscape'} <= profiles.keys():
            raise RuntimeError(f"Display {display.get('name', 'display')} requires portrait and landscape orientations")
        for name, profile in profiles.items():
            if not {'rotate', 'width', 'height'} <= profile.keys():
                raise RuntimeError(f'Display {display.get("name", "display")} {name} profile is incomplete')
        add_inverted_profiles(profiles)
    return config


class DisplayService:
    def __init__(self, config, data_root, live_state=None):
        self.config = config
        self.data_root = Path(data_root)
        self.data_root.mkdir(parents=True, exist_ok=True)
        self.ha = config['home_assistant']
        self.token = environment(self.ha, 'token_env')
        self.panels = [display for display in config['displays'] if display.get('type', 'esp32') == 'esp32']
        self.mqtt_config = config['mqtt']
        self.session = PanelSession()
        self.media_session = requests.Session()
        self.client = None
        if self.panels:
            self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=self.mqtt_config.get('client_id', 'media-wall-' + secrets.token_hex(8)))
            username = self.mqtt_config.get('username') or (environment(self.mqtt_config, 'username_env') if self.mqtt_config.get('username_env') else None)
            password = self.mqtt_config.get('password') or (environment(self.mqtt_config, 'password_env') if self.mqtt_config.get('password_env') else None)
            if username:
                self.client.username_pw_set(username, password)
            self.client.on_connect = self.on_connect
            self.client.on_message = self.on_message
        self.shown = {}
        self.shown_artwork = {}
        self.events = queue.Queue()
        self.menu_requests = queue.Queue(maxsize=32)
        self.orientation = {}
        self.display_playback = {}
        self.panel_retry = {}
        self.selected = None
        self.auto = True
        self.rotation_deadline = time.monotonic() + config.get('source_rotation_seconds', 15)
        self.overlay = {}
        self.overlay_mode = {}
        self.overlay_values = {}
        self.overlay_deadline = {}
        self.overlay_lock = threading.RLock()
        self.active_sources = []
        self.current_profiles = {}
        self.last_ha_success = time.monotonic()
        self.stale = False
        self.pause_started = {}
        self.live_state = live_state or LiveState()
        self.enricher = MetadataEnricher(config.get('providers', {}), self.data_root, self.media_session)
        self.live_artwork_keys = {}
        self.artwork_image_cache = {}
        self.artwork_failures = {}
        from service.channel_logos import ChannelLogos
        self.channel_logos = ChannelLogos(self.data_root)
        self.sd_stores = {}
        self.storage_errors = {}
        self.orientation_applied = set()
        self.controls = queue.Queue()
        self.watercan_panel = WatercanPanel(self, self.live_state.watercan)
        self.idle_pages = IdlePages(self, self.live_state.weather)

    def on_connect(self, client, userdata, flags, reason, properties):
        if reason == 0:
            for display in self.panels:
                client.subscribe(f"hasp/{display['node']}/state/#")

    def on_message(self, client, userdata, message):
        payload = message.payload.decode('utf-8', errors='replace')
        try:
            event = json.loads(payload).get('event')
        except (ValueError, AttributeError):
            event = None
        # Edge objects emit one short-click up. Lost/long/release events must
        # never navigate after a drag or a held touch.
        if re.search(r'/p[134]b20[01]$', message.topic) and event != 'up':
            return
        if event in ('up', 'release'):
            request = self.menu_request(message.topic)
            if request is not None:
                try:
                    self.menu_requests.put_nowait(request)
                except queue.Full:
                    pass  # Bound touch bursts while the broker is unavailable.
                return
        self.events.put((message.topic, payload))

    def menu_request(self, topic):
        for display in self.panels:
            prefix = f"hasp/{display['node']}/state/"
            if not topic.startswith(prefix):
                continue
            button = topic[len(prefix):]
            match = re.fullmatch(r'p([134])b([6789])', button)
            if match:
                page, object_id = map(int, match.groups())
                if page == 3 and not display_feature_enabled(display, 'plants'):
                    return None
                if page == 4 and not display_feature_enabled(display, 'weather'):
                    return None
                return display, f'controls:{page}' if object_id in (7, 8, 9) else f'info:{page}'
            if button in ('p1b1', 'p1b2', 'p1b9', 'p1b19'):
                return display, 1
            if button == 'p1b14':
                return display, 2
            if button == 'p2b23':
                return display, 'back'
            if display_feature_enabled(display, 'plants'):
                if button == 'p3b64':
                    return display, 2
                if button in ('p3b0', 'p3b1', 'p3b2', 'p3b3', 'p3b9') or re.fullmatch(r'p3b(?:[1-3][0-9]|4[0-9])', button):
                    return display, 3
            if display_feature_enabled(display, 'weather'):
                if button == 'p4b64':
                    return display, 2
                if button in ('p4b3', 'p4b9'):
                    return display, 4
        return None

    def command(self, display, command, value, *, timeout=5):
        result = self.client.publish(f"hasp/{display['node']}/command/{command}", str(value), qos=1, retain=False)
        if timeout is None:
            return result  # Queue ordered batches before waiting on their acknowledgements.
        result.wait_for_publish(timeout=timeout)
        if not result.is_published():
            raise RuntimeError('MQTT command timed out')

    def prop(self, display, object_id, key, value):
        self.command(display, 'jsonl', json.dumps({'page': 1, 'id': object_id, key: value}, ensure_ascii=False))

    def transition_to(self, display, source):
        transition = display.get('transition', {})
        if transition.get('mode') != 'black_swap':
            self.prop(display, 2, 'hidden', True)
            self.prop(display, 1, 'src', '')
            self.prop(display, 1, 'src', source)
            return
        self.prop(display, 2, 'hidden', False)
        try:
            time.sleep(transition.get('cover_ms', 100) / 1000)
            # Reload even an unchanged path: the panel may retain an empty or
            # failed decoder result after idle or a controller restart.
            self.prop(display, 1, 'src', '')
            self.prop(display, 1, 'src', source)
            time.sleep(transition.get('settle_ms', 850) / 1000)
        finally:
            # A failed or interrupted update must never leave the physical panel black.
            self.prop(display, 2, 'hidden', True)

    def upload(self, display, filename, content):
        if filename.lower().endswith(('.png', '.jpg', '.jpeg', '.bmp', '.gif', '.webp')):
            raise ValueError('Artwork must be stored on SD, never internal flash')
        response = self.session.post(display['url'].rstrip('/') + '/edit', files={'file': (filename, content, 'image/png')}, timeout=30)
        response.raise_for_status()
        if response.text.strip() != 'Upload OK':
            raise RuntimeError(f"{display['name']}: file upload rejected")

    def active_profile(self, display):
        response = self.session.get(display['url'].rstrip('/') + '/api/config/gui/', timeout=(1, 2))
        response.raise_for_status()
        rotate = response.json().get('rotate')
        for name, profile in display['orientations'].items():
            if profile['rotate'] == rotate:
                return name, profile
        raise RuntimeError(f"{display['name']}: rotation {rotate} has no configured profile")

    def deploy_layout(self, display, profile):
        width, height = profile['width'], profile['height']
        try:
            MenuSDStore(self.session, display['url']).ensure_gear()
        except (SDStorageError, requests.RequestException, OSError, ValueError):
            pass  # The native button remains usable if the icon cannot be loaded.
        plants=display_feature_enabled(display, 'plants')
        weather=display_feature_enabled(display, 'weather')
        all_pages=make_pages(width,height,watercan=plants,weather=weather)
        if plants: all_pages += make_plant_pages(width,height,weather=weather)
        if weather:
            font = Path(__file__).with_name('native_fonts') / 'wall-digits.ttf'
            self.upload(display, font.name, io.BytesIO(font.read_bytes()))
            all_pages += make_weather_pages(width,height,watercan=plants)

        style_pages(all_pages)
        pages=('\n'.join(json.dumps(item) for item in all_pages)+'\n').encode('utf-8')
        self.upload(display, 'pages.jsonl', io.BytesIO(pages))
        # Apply Media navigation immediately as well as saving it for reboot.
        # Recreating its artwork object here could clear an unchanged poster.
        navigation = menu_objects(1, width, height, plants, weather)
        navigation += [item for item in make_pages(width, height, plants, weather) if item.get('id') in (10, 11, 15, 16, 17) and item['page'] == 1]
        for index in range(0, len(navigation), 4):
            self.command(display, 'json', json.dumps(navigation[index:index+4]))
        if getattr(self, 'watercan_panel', None):
            self.command(display, 'clearpage', 3)
            if display_feature_enabled(display, 'plants'):
                extra = make_plant_pages(width, height, weather=weather)
                # Large object-creation batches can be rejected by the panel's
                # JSON capacity (the header/first row disappeared with eight).
                for index in range(0, len(extra), 4):
                    self.command(display, 'json', json.dumps(extra[index:index+4]))
            else:
                self.prop(display, 18, 'hidden', True)
            if not self.watercan_panel.active(display):
                self.command(display, 'page', 1)
        self.command(display, 'clearpage', 4)
        if display_feature_enabled(display, 'weather'):
            extra = make_weather_pages(width, height, watercan=plants)
            for index in range(0, len(extra), 4):
                self.command(display, 'json', json.dumps(extra[index:index+4]))
            self.idle_pages.values.pop(display['name'], None)

    def change_orientation(self, display, name, *, from_web=False):
        profile = display['orientations'][name]
        self.deploy_layout(display, profile)
        response = self.session.post(display['url'].rstrip('/') + '/api/config/gui/', json={'rotate': profile['rotate']}, timeout=10)
        response.raise_for_status()
        self.command(display, 'reboot', '')
        self.orientation.pop(display['name'], None)
        if not hasattr(self, 'orientation_applied'):
            self.orientation_applied = set()
        if not from_web:
            self.orientation_applied.add(display.get('id', display['name']))
            callback = getattr(self, 'save_orientation', None)
            if callback:
                callback(display['id'], name)

    def show_overlay(self, display, show, *, reset_timer=True, page=None, mode=None):
        with self.overlay_lock:
            self._show_overlay(display, show, reset_timer=reset_timer, page=page, mode=mode)

    def _show_overlay(self, display, show, *, reset_timer=True, page=None, mode=None):
        name = display['name']
        if show and not reset_timer and not self.overlay.get(name):
            return  # A late metadata refresh cannot reopen an expired menu.
        if not hasattr(self, 'overlay_mode'):
            self.overlay_mode = {}
        preferences = self.config.get('display_menu', {})
        if show and reset_timer:
            self.overlay_mode[name] = mode or ('controls' if page == 2 or preferences.get('interaction', 'tap_info') == 'tap_menu' else 'info')
        controls = show and self.overlay_mode.get(name, 'info') == 'controls'
        info = show and not controls
        gear = not controls and (show or preferences.get('gear_visibility') == 'always')
        values = self.overlay_values.get(name, {})
        updates = []
        shown = getattr(self, 'shown', {})
        idle = name in shown and shown[name] is None
        for object_id in (10, 11, 15, 16, 17):
            visible = info and object_id in (10, 11, 17) and bool(values.get(object_id))
            if idle and object_id in (10, 11):
                visible = bool(values.get(object_id))
            if getattr(self, 'stale', False) and object_id in (10, 11):
                visible = True  # Outage warning remains readable without opening controls.
            if name in self.storage_errors and object_id in (10, 11):
                visible = True  # Keep the error readable without pinning menu buttons.
            update = {'page': 1, 'id': object_id, 'hidden': not visible}
            profile = getattr(self, 'current_profiles', {}).get(name)
            if profile:
                x = 72 if info else 20
                update.update(x=x, w=profile['width']-x-20)
            updates.append(update)
        for object_id in (9, 12, 13, 14):
            update = {'page': 1, 'id': object_id, 'hidden': not controls}
            if object_id == 13:
                update['text'] = 'Auto: on' if self.playback(display)['auto'] else 'Auto: off'
            updates.append(update)
        if display_feature_enabled(display, 'weather') and not display_feature_enabled(display, 'plants'):
            updates.append({'page':1,'id':19,'hidden':not controls})
        if display_feature_enabled(display, 'plants'):
            updates.extend({'page': 1, 'id': i, 'hidden': not controls} for i in (18, 19))
            plant_view = self.watercan_panel.view(display) if getattr(self, 'watercan_panel', None) else {}
            for i in (9, 60, 63, 64, 66, 61, 62):
                visible = controls and (i not in (61, 62) or plant_view.get('count', 1) > 1) and (i != 63 or display_feature_enabled(display, 'weather'))
                update = {'page': 3, 'id': i, 'hidden': not visible}
                if i == 64:
                    tabs = 3 if display_feature_enabled(display, 'weather') else 2
                    paging = 2 if plant_view.get('count', 1) > 1 else 0
                    update['y'] = 20 + 60 * (tabs + paging)
                updates.append(update)
        if not show:
            active_plant = getattr(self, 'watercan_panel', None) and self.watercan_panel.active(display)
            active_weather = getattr(self, 'idle_pages', None) and self.idle_pages.active(display)
            updates.append('page 4' if active_weather else 'page 3' if active_plant else 'page 1')
        elif page is not None:
            updates.append(f'page {page}')
        if display_feature_enabled(display, 'weather'):
            updates.append({'page':1,'id':65,'hidden':not controls})
            updates.extend({'page': 4, 'id': i, 'hidden': not controls or (i==63 and not display_feature_enabled(display, 'plants'))} for i in (9, 60, 63, 64, 65))
        active_plant = getattr(self, 'watercan_panel', None) and self.watercan_panel.active(display)
        active_weather = getattr(self, 'idle_pages', None) and self.idle_pages.active(display)
        active_page = 4 if active_weather else 3 if active_plant else 1
        for current in (1, *([3] if display_feature_enabled(display, 'plants') else []), *([4] if display_feature_enabled(display, 'weather') else [])):
            updates.append({'page': current, 'id': 6, 'hidden': not controls})
            updates.extend({'page': current, 'id': i, 'hidden': not gear or current != (page if page in (1, 3, 4) else active_page)} for i in (7, 8))
        if show:
            active_plant = getattr(self, 'watercan_panel', None) and self.watercan_panel.active(display)
            active_weather = getattr(self, 'idle_pages', None) and self.idle_pages.active(display)
            menu_page = page if page in (1, 3, 4) else 4 if active_weather else 3 if active_plant else 1
            # Reveal the visible page's buttons first. Other pages stay hidden
            # until selected; expiry still clears controls on every page.
            updates = [u for u in updates if isinstance(u, str) or u['page'] == menu_page]
            updates.sort(key=lambda u: isinstance(u, str) or u.get('id') in (10, 11, 15, 16, 17))
        opened_at = time.monotonic()
        if show and reset_timer:
            # Even a partially delivered reveal must expire after a disconnect.
            self.overlay[name] = True
            self.overlay_deadline[name] = opened_at + self.config.get('overlay_seconds', 10)
        # The native JSON parser can silently reject a combined multi-page
        # menu batch. A broker acknowledgement does not prove it was applied.
        pending = []
        for index in range(0, len(updates), 4):
            pending.append(self.command(display, 'json', json.dumps(updates[index:index+4]), timeout=None))
        for result in pending:
            remaining = 2 - (time.monotonic() - opened_at)
            if remaining <= 0:
                raise RuntimeError('Menu command deadline exceeded')
            result.wait_for_publish(timeout=min(1, remaining))
            if not result.is_published():
                raise RuntimeError('MQTT menu command timed out')
        self.overlay[name] = show

    def expire_overlays(self):
        with self.overlay_lock:
            now = time.monotonic()
            for display in self.panels:
                name = display['name']
                if self.overlay.get(name) and now >= self.overlay_deadline.get(name, float('inf')):
                    try:
                        self._show_overlay(display, False, reset_timer=False)
                    except (RuntimeError, OSError, ValueError):
                        continue  # Retry this panel without delaying other menu expirations.

    def overlay_timer(self, stop):
        # Menu-only interactions never wait behind panel HTTP, image transfers
        # or poster rendering on the main display worker.
        requests_queue = getattr(self, 'menu_requests', None)
        while not stop.is_set():
            try:
                request = None
                if requests_queue is None:
                    stop.wait(0.1)
                else:
                    try:
                        request = requests_queue.get(timeout=0.1)
                    except queue.Empty:
                        pass
                if stop.is_set():
                    break
                if request is not None:
                    display, page = request
                    mode = None
                    if isinstance(page, str) and page.startswith(('controls:', 'info:')):
                        mode, number = page.split(':')
                        page = int(number)
                    if page == 'back':
                        active_plant = getattr(self, 'watercan_panel', None) and self.watercan_panel.active(display)
                        active_weather = getattr(self, 'idle_pages', None) and self.idle_pages.active(display)
                        page = 4 if active_weather else 3 if active_plant else 1
                        mode = 'info'
                    elif mode is None and page in (1, 3, 4) and self.overlay.get(display['name']) and getattr(self, 'overlay_mode', {}).get(display['name']) == 'controls':
                        mode = 'info'  # Content outside the menu dismisses controls, including tap_menu mode.
                    self.show_overlay(display, True, page=page, mode=mode)
                self.expire_overlays()
            except (RuntimeError, OSError, ValueError):
                # Keep retrying while MQTT reconnects; media fetching must not own this clock.
                stop.wait(1)

    def playback(self, display):
        if not hasattr(self, 'display_playback'):
            self.display_playback = {}
        return self.display_playback.setdefault(display['name'], {
            'selected': None, 'auto': True, 'deadline': 0})

    def display_source(self, display, *, advance=False):
        assigned = display.get('source_ids')
        sources = [source for source in self.active_sources
                   if assigned is None or source['id'] in assigned]
        state = self.playback(display)
        now = time.monotonic()
        expired = state['selected'] is not None and state['auto'] and now >= state['deadline'] and len(sources) > 1
        selected = select_source(sources, state['selected'], advance=advance or expired)
        selected_id = selected['id'] if selected else None
        if advance or expired or selected_id != state['selected']:
            state['deadline'] = now + self.config.get('source_rotation_seconds', 15)
        state['selected'] = selected_id
        return selected

    def choose_next(self, sources):
        source = select_source(sources, self.selected, advance=True)
        self.selected = source['id'] if source else None
        self.rotation_deadline = time.monotonic() + self.config.get('source_rotation_seconds', 15)
        return source

    def fetch_source(self, source):
        if 'entity' in source:  # Compatibility with legacy standalone configs.
            return self.fetch_player(source)
        failures = []
        for slot in ('video', 'music'):
            player = source.get(slot)
            if not player:
                continue
            config = {**player, 'id': source['id'], 'label': source.get('label', source['id']), '_slot': slot}
            config.setdefault('kind', 'music' if slot == 'music' else 'tv')
            try:
                active = self.fetch_player(config)
            except requests.RequestException as error:
                failures.append(error)
                continue
            if active:
                active['slot'] = slot
                return active
        if failures:
            raise failures[0]
        return None

    def fetch_player(self, source):
        entity = source['entity']
        plex_item, ha_error = None, None
        try:
            response = getattr(self, 'media_session', self.session).get(
                self.ha['url'].rstrip('/') + '/api/states/' + entity,
                headers={'Authorization': 'Bearer ' + self.token}, timeout=10)
            response.raise_for_status()
            state = response.json()
        except requests.RequestException as error:
            ha_error = error
            state = {'state': 'unavailable'}
        if (state['state'] not in ('playing', 'paused') and source.get('plex_client_id')
                and source.get('_slot') != 'music' and source.get('kind') != 'sonos'
                and hasattr(self, 'enricher')):
            try:
                fallback = self.enricher.playback(source['plex_client_id'])
            except (requests.RequestException, OSError, ValueError, TypeError, KeyError):
                fallback = None
            if fallback:
                state, plex_item = fallback
        if ha_error and plex_item is None:
            # A removed entity must not discard playback from other rooms.
            if ha_error.response is None or ha_error.response.status_code != 404:
                raise ha_error
        if state['state'] not in ('playing', 'paused'):
            self.live_state.operations.inactive(source['id'], source['entity'])
            return None
        attributes = state.get('attributes', {})
        if state['state'] == 'paused':
            # HA's transition time covers a controller restart. Once observed,
            # a pause can only be reset by playing, never by metadata changes.
            now = time.time()
            try:
                reported = datetime.fromisoformat(state['last_changed'].replace('Z', '+00:00'))
                since = reported.replace(tzinfo=timezone.utc).timestamp() if reported.tzinfo is None else reported.timestamp()
                if since > now:
                    since = now
            except (KeyError, AttributeError, TypeError, ValueError):
                since = now
            previous = self.pause_started.get(entity)
            if previous is not None:
                since = min(since, previous)
            self.pause_started[entity] = since
            if now - since >= 300:
                return None
        else:
            self.pause_started.pop(entity, None)
        if is_tv_audio(source, attributes):
            return None
        image = attributes.get(source.get('artwork', 'entity_picture'))
        media_type = str(attributes.get('media_content_type') or source.get('kind') or '').lower()
        if media_type in ('episode', 'tvshow', 'series'):
            media_type = 'tv'
        elif media_type in ('track', 'music') or source.get('kind') == 'sonos' or source.get('_slot') == 'music':
            media_type = 'music'
        elif media_type in ('movie', 'video'):
            media_type = 'movie'
        youtube = (attributes.get('app_id') == 'com.google.ios.youtube'
                   or str(attributes.get('app_name', '')).lower() == 'youtube')
        if youtube:
            media_type = 'video'
        timing_operation, timing_new = None, False
        detected_at = time.perf_counter()
        content_id = attributes.get('media_content_id')
        signature = (content_id,) if content_id else (attributes.get('media_title'), attributes.get('media_series_title'), attributes.get('media_season'), attributes.get('media_episode'))
        if media_type in ('movie', 'tv'):
            timing_operation, timing_new = self.live_state.operations.movie(source['id'], source['entity'], signature, self.panels)
        result = {'id': source['id'], 'label': source.get('label', source['id']),
                  'entity': source['entity'],
                  'app_id': attributes.get('app_id'), 'app_name': attributes.get('app_name'),
                  'channel': attributes.get('media_channel'),
                  'title': attributes.get('media_title') or attributes.get('friendly_name') or source['id'],
                  'subtitle': attributes.get('media_artist') or attributes.get('media_album_name') or state['state'],
                  'image': image, 'ha_image': image, 'media_type': media_type or None, 'state': state['state'],
                  'artist': attributes.get('media_artist'), 'album': attributes.get('media_album_name'),
                  'year': attributes.get('media_year') or attributes.get('year'),
                  'series_title': attributes.get('media_series_title'),
                  'season': attributes.get('media_season'), 'episode': attributes.get('media_episode'),
                  'episode_title': attributes.get('media_title') if media_type == 'tv' else None,
                  'duration': attributes.get('media_duration'),
                  'position': playback_position(attributes.get('media_position'), attributes.get('media_duration'),
                                                state['state'], attributes.get('media_position_updated_at')),
                  'source_name': attributes.get('source') or attributes.get('app_name') or source.get('label', source['id'])}
        if timing_operation:
            result['timing_operation'] = timing_operation
            result['_timing_new'] = timing_new
        ha_position = result['position']
        if hasattr(self, 'enricher') and not youtube:
            if plex_item is not None:
                result = self.enricher.enrich(result, plex_item=plex_item)
                result['playback_provider'] = 'Plex'
            elif source.get('plex_client_id'):
                result = self.enricher.enrich(result, plex_client_id=source['plex_client_id'])
            else:
                result = self.enricher.enrich(result)
        # Some Apple TV/Plex entities report "music" for video. Preserve the
        # pre-provider observation time when enrichment confirms movie/TV playback.
        if not timing_operation and result.get('media_type') in ('movie', 'tv'):
            if not content_id:
                signature = (result.get('title'), result.get('series_title'), result.get('season'), result.get('episode'))
            timing_operation, timing_new = self.live_state.operations.movie(source['id'], source['entity'], signature, self.panels, started=detected_at)
            result['timing_operation'], result['_timing_new'] = timing_operation, timing_new
        # Provider metadata must not replace HA's timestamp-aware playback
        # position with a cached Plex session offset. Plex remains a fallback.
        if ha_position is not None:
            result['position'] = playback_position(ha_position, result.get('duration'))
        result['image_candidates'] = self.artwork_candidates(result, source)
        if result['image_candidates']:
            result['image'] = result['image_candidates'][0]['url']
        return result

    @staticmethod
    def artwork_candidates(source, config):
        """Return ordered internal candidates without exposing credentials in URLs."""
        candidates = []

        def add(url, provider, transport, public_url=None):
            if url and url not in {item['url'] for item in candidates}:
                item = {'url': url, 'provider': provider, 'transport': transport}
                if public_url:
                    item['public_url'] = public_url
                candidates.append(item)

        identity = ' '.join(str(value or '') for value in
                            (config.get('kind'), config.get('entity'), source.get('label'), source.get('source_name'))).lower()
        ha_provider = 'Spotify via Home Assistant' if 'spotify' in identity else 'Home Assistant'
        ha = (source.get('ha_image'), ha_provider, 'home_assistant')
        kind = source.get('media_type')
        if kind == 'music':
            is_plex = 'plex' in identity
            if is_plex:
                first, second = ('plex_album_image', 'plex_track_image')
                if config.get('music_artwork_priority', 'album_first') == 'track_first':
                    first, second = second, first
                labels = {'plex_album_image': 'Plex album', 'plex_track_image': 'Plex track'}
                add(source.get(first), labels[first], 'plex')
                add(source.get(second), labels[second], 'plex')
            add(*ha)
        elif kind in ('movie', 'tv'):
            tmdb = (source.get('tmdb_image'), 'TMDB', 'public', source.get('tmdb_image'))
            plex = (source.get('plex_image'), 'Plex', 'plex')
            if config.get('artwork_priority', 'tmdb_first') == 'plex_first':
                add(*plex)
                add(*tmdb)
            else:
                add(*tmdb)
                add(*plex)
            add(*ha)
        else:
            add(*ha)
        return candidates

    def resolve_artwork(self, source):
        """Download the first usable candidate and retain it for panel and browser paths."""
        if getattr(self, 'media_stop', None) is not None and self.media_stop.is_set():
            return None
        now = time.monotonic()
        for candidate in source.get('image_candidates', []):
            if getattr(self, 'media_stop', None) is not None and self.media_stop.is_set():
                return None
            identity = (source.get('artist'), source.get('album')) if source.get('media_type') == 'music' and source.get('album') and candidate['provider'] != 'Plex track' else (source.get('series_title') or source.get('title'), source.get('album'))
            key = (candidate['transport'], candidate['url'], *identity,
                   source.get('app_id'), source.get('app_name'), source.get('channel'))
            cached = self.artwork_image_cache.get(source['id'])
            if cached and cached[0] == key:
                image = cached[1].copy()
            else:
                failure_key = (source['id'], key)
                if self.artwork_failures.get(failure_key, 0) > now:
                    continue
                try:
                    with measure('poster.download_decode', operation_id=source.get('timing_operation'), source=source['id'], provider=candidate['provider']):
                        image = self.fetch_image(candidate)
                except (requests.RequestException, OSError, ValueError):
                    self.artwork_failures[failure_key] = now + 30
                    continue
                self.artwork_image_cache[source['id']] = (key, image.copy())
                self.artwork_failures.pop(failure_key, None)
            source['image'] = candidate['url']
            source['_artwork_key'] = key
            source['_artwork_image'] = image
            source['_timing_cache_hit'] = bool(cached and cached[0] == key)
            source['artwork_provider'] = candidate['provider']
            source.pop('artwork_public_url', None)
            if candidate.get('public_url'):
                source['artwork_public_url'] = candidate['public_url']
            return source
        logos = getattr(self, 'channel_logos', None)
        match = logos.match(source) if logos else None
        if match:
            digest, image = match
            key = ('channel-logo', digest)
            source['_artwork_key'], source['_artwork_image'] = key, image
            source['_timing_cache_hit'] = False
            source['artwork_provider'] = 'Channel/app logo'
            source['image'] = None
            source.pop('artwork_public_url', None)
            return source
        # Missing or failed artwork must not hide confirmed playback or reuse
        # another title's cached poster. Retry failed providers on the next poll
        # once their normal cooldown expires.
        key = ('playback-card', *(source.get(name) for name in
                ('title', 'artist', 'subtitle', 'source_name', 'label')))
        cached = self.artwork_image_cache.get(source['id'])
        image = cached[1].copy() if cached and cached[0] == key else playback_card(source)
        self.artwork_image_cache[source['id']] = (key, image.copy())
        source['_artwork_key'], source['_artwork_image'] = key, image
        source['_timing_cache_hit'] = bool(cached and cached[0] == key)
        source['artwork_provider'] = 'Playback information (no artwork)'
        source.pop('artwork_public_url', None)
        return source

    def fetch_image(self, candidate):
        if isinstance(candidate, str):
            candidate = {'url': candidate, 'transport': 'home_assistant'}
        image_url = candidate['url']
        transport = candidate.get('transport')
        if transport == 'plex':
            plex = self.config.get('providers', {}).get('plex', {})
            if not plex.get('server_url') or not plex.get('token'):
                raise ValueError('Plex artwork is not configured')
            url = urljoin(plex['server_url'].rstrip('/') + '/', image_url.lstrip('/'))
            headers = {'X-Plex-Token': plex['token'], 'Accept': 'image/*'}
        else:
            url = urljoin(self.ha['url'], image_url)
            headers = ({'Authorization': 'Bearer ' + self.token}
                       if transport == 'home_assistant' and urlparse(url).netloc == urlparse(self.ha['url']).netloc else {})
        response = getattr(self, 'media_session', self.session).get(url, headers=headers, timeout=15)
        response.raise_for_status()
        with Image.open(io.BytesIO(response.content)) as image:
            image.load()
            return image.convert('RGB')

    @staticmethod
    def _clock(seconds):
        try:
            seconds = max(0, int(seconds))
        except (TypeError, ValueError):
            return ''
        return f'{seconds // 60}:{seconds % 60:02d}'

    def metadata_lines(self, source):
        kind = source.get('media_type')
        if kind == 'music':
            detail = ' - '.join(str(value) for value in (source.get('artist'), source.get('album'), source.get('year')) if value)
        elif kind == 'tv':
            episode = ''
            if source.get('season') is not None and source.get('episode') is not None:
                episode = f"S{source['season']} E{source['episode']}"
            detail = ' - '.join(str(value) for value in (episode, source.get('episode_title'), source.get('year'),
                              source.get('genre'), f"{float(source['rating']):.1f}" if source.get('rating') is not None else None) if value)
        else:
            detail = ' - '.join(str(value) for value in (source.get('year'), source.get('genre'),
                              f"{source['runtime']} min" if source.get('runtime') else None,
                              f"{float(source['rating']):.1f}" if source.get('rating') is not None else None) if value)
        overview = panel_text(source.get('overview'))
        limit = 145
        if len(overview) > limit:
            overview = overview[:limit - 3].rstrip() + '...'
        progress = ''
        position = playback_position(source.get('position'), source.get('duration'))
        duration = playback_position(source.get('duration'))
        if position is not None and duration is not None and duration > 0:
            progress = f"{self._clock(position)} / {self._clock(duration)}"
        source_name = source.get('source_name') or source.get('label')
        if source.get('state') == 'paused':
            source_name = f'{source_name} - Paused' if source_name else 'Paused'
        return panel_text(detail), panel_text(overview), panel_text(source_name), progress

    def cache_live_artwork(self, source):
        key = source.get('_artwork_key')
        if (self.live_artwork_keys.get(source['id']) == key
                and self.live_state.image(source['id']) is not None):
            return
        try:
            image = source['_artwork_image']
            with measure('poster.web_cache_encode', operation_id=source.get('timing_operation'), source=source['id']):
                self.live_state.put_artwork(source['id'], image)
            self.live_artwork_keys[source['id']] = key
        except (KeyError, OSError, ValueError):
            pass

    def poll_sources(self, stop=None):
        """Build a snapshot; only the display thread commits it."""
        active = []
        for config in self.config['media']['sources']:
            if stop is not None and stop.is_set():
                return []
            started = time.perf_counter()
            source = self.fetch_source(config)
            if source and source.get('_timing_new'):
                elapsed('media.lookup', started, source=config['id'], operation_id=source.get('timing_operation'))
            if source:
                resolve_started = time.perf_counter()
                source = self.resolve_artwork(source)
                if source and not source.get('_timing_cache_hit'):
                    elapsed('poster.resolve', resolve_started, source=source['id'], operation_id=source.get('timing_operation'))
                if source:
                    active.append(source)
        return active

    def refresh_sources(self):
        """Synchronous single-poll path for CLI verification."""
        self.apply_sources(self.poll_sources(), time.monotonic())

    def apply_sources(self, active, completed_at):
        self.active_sources = active
        self.last_ha_success = completed_at
        if self.stale:
            # The stale label overwrote these fields even when media did not
            # change. Force the normal metadata to be sent on recovery.
            for display in self.panels:
                self.shown.pop(display['name'], None)
        self.stale = False
        for source in active:
            self.cache_live_artwork(source)
            if source.get('timing_operation'):
                self.live_state.operations.ready(source['timing_operation'], source.get('_timing_cache_hit', False))
        self.live_state.update(active, False)
        history = getattr(self.live_state, 'history', None)
        if history:
            try:
                history.observe(active)
            except (OSError, sqlite3.Error):
                print('Recently played data could not be recorded.', flush=True)

    def render(self, display, source, profile):
        operation = source.get('timing_operation') if source else None
        target = 'panel:' + display.get('id', display['name'])
        pending = operation and self.live_state.operations.awaiting_submission(operation, target)
        if pending:
            self.live_state.operations.selected(operation, target)
            self.command(display, 'render_begin', json.dumps({'id': operation}))
        key = tuple(source.get(name) for name in ('id', 'title', 'subtitle', 'overview', 'position', 'duration', 'state')) if source else None
        if not source:
            if display['name'] in self.shown and self.shown[display['name']] is None:
                return
            self.prop(display, 1, 'hidden', True)
            # Hiding for idle invalidates the displayed artwork, even if the
            # next source uses the same cached poster. Resume must show it and
            # restore the SD current reference again.
            self.shown_artwork.pop(display['name'], None)
            if display['name'] in self.sd_stores:
                self.sd_stores[display['name']].clear_current()
            self.prop(display, 10, 'text', 'Nothing playing')
            self.prop(display, 11, 'text', 'Waiting for an active media source')
            for object_id in (10, 11):
                self.prop(display, object_id, 'hidden', False)
            for object_id in (15, 16, 17):
                self.prop(display, object_id, 'text', '')
            self.overlay_values[display['name']] = {10: 'Nothing playing', 11: 'Waiting for an active media source'}
            if self.overlay.get(display['name']):
                self.show_overlay(display, True, reset_timer=False)
            self.shown[display['name']] = key
            return
        artwork_key = (source['id'], source.get('_artwork_key'), profile['width'], profile['height'])
        artwork_changed = artwork_key != self.shown_artwork.get(display['name'])
        if artwork_changed:
            with measure('poster.resize_encode', operation_id=source.get('timing_operation'), source=source['id'], display=display['name']):
                image = fit_artwork(source['_artwork_image'], (profile['width'], profile['height']))
                encoded = io.BytesIO()
                image.save(encoded, format='PNG', optimize=True)
            name = display['name']
            store = self.sd_stores.setdefault(name, SDArtworkStore(self.session, display['url']))
            try:
                with measure('poster.sd_prepare', operation_id=source.get('timing_operation'), source=source['id'], display=name):
                    path = store.prepare(source, encoded.getvalue(), (profile['width'], profile['height']))
                with measure('poster.panel_commands', operation_id=source.get('timing_operation'), source=source['id'], display=name):
                    self.transition_to(display, 'S:' + path)
                    self.prop(display, 1, 'hidden', False)
                with measure('poster.sd_index', operation_id=source.get('timing_operation'), source=source['id'], display=name):
                    store.displayed(source, path)
            except (SDStorageError, requests.RequestException, OSError, ValueError) as error:
                self.storage_errors[name] = str(error) if isinstance(error, SDStorageError) else 'SD artwork update failed'
                self.prop(display, 10, 'text', 'SD artwork unavailable')
                self.prop(display, 11, 'text', self.storage_errors[name] + ' - keeping last image')
                for object_id in (10, 11): self.prop(display, object_id, 'hidden', False)
                # Retain the previous LVGL image and retry the SD path on the next poll.
                store.loaded = False
                if pending:
                    self.live_state.operations.finish(operation, target, 'degraded')
                return
            self.shown_artwork[name] = artwork_key
            if self.storage_errors.pop(name, None):
                self.shown.pop(name, None)
                self.show_overlay(display, True, reset_timer=False)
        if key == self.shown.get(display['name']):
            if pending:
                self.commit_render(display, operation, 1, source, cache_hit=None if artwork_changed else True)
            return
        title = source.get('series_title') if source.get('media_type') == 'tv' else source.get('title')
        self.prop(display, 10, 'text', panel_text(title or source['title']))
        detail, overview, source_name, progress = self.metadata_lines(source)
        if source.get('state') == 'paused':
            progress = 'Paused' + (' - ' + progress if progress else '')
        self.prop(display, 11, 'text', detail or panel_text(source.get('subtitle')))
        self.prop(display, 15, 'text', overview)
        self.prop(display, 16, 'text', source_name)
        self.prop(display, 17, 'text', progress)
        self.overlay_values[display['name']] = {10: title or source['title'], 11: detail or source.get('subtitle'),
                                                15: overview, 16: source_name, 17: progress}
        if self.overlay.get(display['name']):
            self.show_overlay(display, True, reset_timer=False)
        elif self.shown.get(display['name']) is None:
            # Resume clears the always-visible idle message without opening a menu.
            for object_id in (10, 11):
                self.prop(display, object_id, 'hidden', True)
        self.shown[display['name']] = key
        if pending:
            self.commit_render(display, operation, 1, source, cache_hit=None if artwork_changed else True)

    def commit_render(self, display, operation, page, source=None, hits=0, misses=0, degraded=False, images=None, cache_hit=None):
        target = 'panel:' + display.get('id', display['name'])
        if source:
            store = self.sd_stores.get(display['name'])
            hit = bool(getattr(store, 'last_cache_hit', True)) if cache_hit is None else cache_hit
            hits, misses = int(hit), int(not hit)
        if self.live_state.operations.submitted(operation, target, hits, misses):
            paths = images or []
            if source:
                store = self.sd_stores.get(display['name'])
                if store and store.index and store.index.get('current'):
                    paths = ['S:' + store.index['current']]
            self.command(display, 'render_commit', json.dumps({'id': operation, 'page': page, 'images': paths, 'degraded': degraded}))

    def run(self, once=False, stop_event=None):
        stop_event = stop_event or threading.Event()
        if self.client:
            self.client.connect(self.mqtt_config['host'], self.mqtt_config.get('port', 1883), 60)
            self.client.loop_start()
        timer_stop = threading.Event()
        timer = threading.Thread(target=self.overlay_timer, args=(timer_stop,), daemon=True, name='overlay-timer')
        timer.start()
        media = None
        if not once:
            media = MediaWorker(self.poll_sources, self.config.get('poll_seconds', 3))
            self.media_stop = media.stop
            media.start()
        next_panel_poll = 0
        next_plant_refresh = 0
        try:
            while True:
                for _ in range(self.controls.qsize()):
                    display_id = self.controls.get_nowait()
                    display = next((d for d in self.panels if d.get('id') == display_id), None)
                    if display is None:
                        continue
                    try:
                        self.command(display, 'reboot', '')
                    except (RuntimeError, OSError, ValueError):
                        self.controls.put(display_id)
                        self.panel_retry[display['name']] = time.monotonic() + 3
                    else:
                        name = display['name']
                        self.orientation.pop(name, None)
                        self.shown.pop(name, None)
                        self.shown_artwork.pop(name, None)
                        self.sd_stores.pop(name, None)
                        self.panel_retry[name] = time.monotonic() + 30
                    self.live_state.display_status(display_id, 'retrying')
                self.live_state.operations.expire()
                while not self.events.empty():
                    topic, payload = self.events.get()
                    if topic.endswith('/render_complete'):
                        try:
                            report = json.loads(payload)
                            display = next((d for d in self.panels if topic == f"hasp/{d['node']}/state/render_complete"), None)
                            if display and report.get('outcome') in ('ready', 'degraded'):
                                self.live_state.operations.finish(report.get('id'), 'panel:' + display.get('id', display['name']), report['outcome'])
                        except (ValueError, AttributeError):
                            pass
                        continue
                    try:
                        event = json.loads(payload).get('event')
                    except (ValueError, AttributeError):
                        continue
                    if event not in ('up', 'release'):
                        continue
                    for display in self.panels:
                        if not topic.startswith(f"hasp/{display['node']}/state/"):
                            continue
                        try:
                            if getattr(self, 'idle_pages', None) and self.idle_pages.event(display, topic):
                                pass
                            elif getattr(self, 'watercan_panel', None) and self.watercan_panel.event(display, topic):
                                pass
                            elif topic.endswith(('/p1b1', '/p1b2', '/p1b9', '/p1b19')):
                                self.show_overlay(display, True)
                            elif topic.endswith('/p1b12'):
                                source = self.display_source(display, advance=True)
                                if display['name'] in self.current_profiles:
                                    self.render(display, source, self.current_profiles[display['name']])
                                self.show_overlay(display, True, mode='controls')
                            elif topic.endswith('/p1b13'):
                                state = self.playback(display)
                                state['auto'] = not state['auto']
                                state['deadline'] = time.monotonic() + self.config.get('source_rotation_seconds', 15)
                                self.show_overlay(display, True, mode='controls')
                            elif topic.endswith('/p1b14'):
                                self.show_overlay(display, True, page=2)
                            elif any(topic.endswith(f'/p2b{button}') for button in PANEL_ORIENTATION_BUTTONS):
                                button = int(topic.rsplit('b', 1)[1])
                                self.change_orientation(display, PANEL_ORIENTATION_BUTTONS[button])
                            elif topic.endswith('/p2b23'):
                                active_plant = getattr(self, 'watercan_panel', None) and self.watercan_panel.active(display)
                                active_weather = getattr(self, 'idle_pages', None) and self.idle_pages.active(display)
                                self.show_overlay(display, True, page=4 if active_weather else 3 if active_plant else 1)
                        except (requests.RequestException, RuntimeError, OSError, ValueError):
                            self.panel_retry[display['name']] = time.monotonic() + 30
                updated = False
                if once:
                    try:
                        self.refresh_sources()
                    except requests.RequestException:
                        self.stale = time.monotonic() - self.last_ha_success >= self.config.get('stale_data_seconds', 20)
                        self.live_state.set_stale(self.stale)
                else:
                    result = media.latest()
                    if result is not None:
                        completed_at, active = result
                        self.apply_sources(active, completed_at)
                        updated = True
                    stale = time.monotonic() - self.last_ha_success >= self.config.get('stale_data_seconds', 20)
                    if stale != self.stale:
                        self.stale = stale
                        self.live_state.set_stale(stale)
                        updated = True
                if once or updated or time.monotonic() >= next_panel_poll:
                    next_panel_poll = time.monotonic() + self.config.get('poll_seconds', 3)
                    for display in self.panels:
                        if time.monotonic() < self.panel_retry.get(display['name'], 0):
                            continue
                        try:
                            if 'media' in display.get('modules', []):
                                name, profile = self.active_profile(display)
                                display_id = display.get('id', display['name'])
                                preferred = display.get('preferred_orientation')
                                if preferred and display_id not in self.orientation_applied:
                                    if name != preferred:
                                        self.live_state.display_status(display_id, 'applying')
                                        self.change_orientation(display, preferred, from_web=True)
                                        self.panel_retry[display['name']] = time.monotonic() + 30
                                        continue
                                    self.orientation_applied.add(display_id)
                                self.current_profiles[display['name']] = profile
                                if self.orientation.get(display['name']) != name:
                                    self.deploy_layout(display, profile)
                                    self.orientation[display['name']] = name
                                    self.show_overlay(display, False)
                                    if getattr(self, 'watercan_panel', None):
                                        self.watercan_panel.reset(display)
                                if self.stale:
                                    self.prop(display, 10, 'text', 'Home Assistant unavailable')
                                    self.prop(display, 11, 'text', 'Data is stale - reconnecting...')
                                    for object_id in (10, 11):
                                        self.prop(display, object_id, 'hidden', False)
                                else:
                                    source = self.display_source(display)
                                    if display_feature_enabled(display, 'weather') or display_feature_enabled(display, 'plants'):
                                        self.idle_pages.tick(display, source, profile)
                                    weather_active = display_feature_enabled(display, 'weather') and self.idle_pages.active(display)
                                    plant_active = getattr(self, 'watercan_panel', None) and self.watercan_panel.active(display)
                                    if not weather_active and not plant_active:
                                        self.render(display, source, profile)
                                if getattr(self, 'watercan_panel', None) and display_feature_enabled(display, 'plants'):
                                    self.watercan_panel.render(display, profile)
                                if display_feature_enabled(display, 'weather'):
                                    self.idle_pages.render(display, profile)
                                self.live_state.display_status(display_id, 'ready')
                        except (requests.RequestException, RuntimeError, OSError, ValueError):
                            self.panel_retry[display['name']] = time.monotonic() + 30
                            self.live_state.display_status(display.get('id', display['name']), 'retrying')
                if once:
                    return
                if getattr(self, 'watercan_panel', None) and time.monotonic() >= next_plant_refresh:
                    next_plant_refresh = time.monotonic() + 1
                    for display in self.panels:
                        profile = self.current_profiles.get(display['name'])
                        if profile and self.watercan_panel.active(display) and time.monotonic() >= self.panel_retry.get(display['name'], 0):
                            try:
                                self.watercan_panel.render(display, profile)
                            except (requests.RequestException, RuntimeError, OSError, ValueError):
                                self.panel_retry[display['name']] = time.monotonic() + 30
                if stop_event.wait(min(self.config.get('poll_seconds', 3), 0.2)):
                    return
        finally:
            timer_stop.set()
            if media:
                media.close()
            if self.client:
                self.client.disconnect()
                self.client.loop_stop()
            timer.join(timeout=6)


class ServiceRunner:
    """Restart the display worker after an accepted settings change."""
    def __init__(self, store, live_state):
        self.store = store
        self.live_state = live_state
        self.lock = threading.Lock()
        self.stop_event = None
        self.shutdown_event = threading.Event()
        self.thread = None
        self.controls = queue.Queue()
        self.plants = PlantWorker(store, live_state.watercan, store.root)
        self.weather = WeatherWorker(store, live_state.weather)

    def start(self):
        self.plants.start()
        self.weather.start()
        self.thread = threading.Thread(target=self._run, daemon=True, name='display-service')
        self.thread.start()

    def _run(self):
        while not self.shutdown_event.is_set():
            settings = self.store.snapshot()
            if not settings['media']['sources'] or not settings['displays']:
                self.shutdown_event.wait(1)
                continue
            stop = threading.Event()
            with self.lock:
                self.stop_event = stop
            try:
                worker = DisplayService(self.store.effective_config(), self.store.root, self.live_state)
                worker.save_orientation = self.store.remember_panel_orientation
                worker.controls = self.controls
                for display in worker.panels:
                    self.live_state.display_status(display['id'], 'applying')
                worker.run(stop_event=stop)
            except (RuntimeError, requests.RequestException, OSError, ValueError) as error:
                print(f'Display service waiting to retry: {type(error).__name__}: {error}', flush=True)
                self.live_state.set_stale(True)
                for display in self.store.effective_config()['displays']:
                    if display.get('type', 'esp32') == 'esp32':
                        self.live_state.display_status(display['id'], 'retrying')
            if not self.shutdown_event.is_set() and not stop.is_set():
                self.shutdown_event.wait(5)

    def restart(self):
        self.live_state.operations.cancel_pending()
        self.plants.refresh_settings()
        with self.lock:
            if self.stop_event:
                self.stop_event.set()

    def reboot_panel(self, display_id):
        self.controls.put(display_id)

    def stop(self):
        self.shutdown_event.set()
        self.restart()
        self.plants.close()
        self.weather.close()
        if self.thread:
            self.thread.join(timeout=15)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', default='/config/display-service.yaml')
    parser.add_argument('--data', default='/data')
    parser.add_argument('--once', action='store_true')
    parser.add_argument('--preview-only', action='store_true', help='Serve simulated preview without HA or MQTT')
    parser.add_argument('--web-port', type=int, default=8080)
    parser.add_argument('--web-host', default='0.0.0.0')
    parser.add_argument('--reset-admin', action='store_true', help='Clear the administrator account and sessions; retain device settings')
    args = parser.parse_args()
    from service.web import start_preview
    from service.playback_history import PlaybackHistory
    timing_log = configure(args.data)
    store = SettingsStore(args.data, args.config, os.environ)
    if args.reset_admin:
        store.reset_admin()
        print('Administrator reset. Open the login page to create your account.', flush=True)
        return
    live_state = LiveState()
    live_state.history = PlaybackHistory(store.root)
    runner = None if args.preview_only else ServiceRunner(store, live_state)
    if runner:
        runner.start()
    server = start_preview(args.web_port, args.web_host, settings=store, live_state=live_state,
                           on_apply=runner.restart if runner else None,
                           on_reboot=runner.reboot_panel if runner else None, timing_log=timing_log)
    try:
        if args.once and not args.preview_only:
            runner.stop()
            DisplayService(store.effective_config(), args.data, live_state).run(once=True)
            return
        threading.Event().wait()
    finally:
        if runner:
            runner.stop()
        server.shutdown()
        server.server_close()
        timing_log.close()


if __name__ == '__main__':
    main()
