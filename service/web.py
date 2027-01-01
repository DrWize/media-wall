"""Authenticated admin UI, live/simulated preview and panel captures."""
from __future__ import annotations

from service.timing import TimingLog, browser_records

import io
import base64
import binascii
import math
import re
import json
import sqlite3
import os
import secrets
import shutil
import sqlite3
import threading
import time
from html import escape
from datetime import datetime, timezone
from functools import lru_cache
from http import cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, quote

from PIL import Image, ImageDraw
import paho.mqtt.client as mqtt
import requests

from service.media import fit_artwork, select_source
from service.providers import check_plex_signin, start_plex_signin
from service.version import VERSION, BUILD_DATE
from service.display_access import LaunchCodes
from service.channel_logos import ChannelLogos
from service.logo_api_keys import LogoAPIKeys
from service.display_menu import SPEC, timings
from service.settings import SessionManager, SESSION_LIFETIME, display_feature_enabled
from service.state import LiveState
from service.onboarding import progress, public_progress, save_progress, discover, merge_discovery, preview_media, required as onboarding_required
from service.playback_probe import PlaybackProbe
from service.playback_history import PlaybackHistory
from service import maintenance, settings_transfer


SSH_HOST_PATH = Path('/etc/media-wall/ssh-host')

SOURCES = [
    {'id': 'music', 'label': 'Sonos · simulated', 'title': 'Kvällsljus',
     'subtitle': 'Studio North · Northern Skies', 'artist': 'Studio North',
     'album': 'Northern Skies', 'media_type': 'music', 'artwork_provider': 'Simulation',
     'color': '#ca764d', 'size': (600, 600)},
    {'id': 'movie', 'label': 'Plex · simulated', 'title': 'The Quiet Orbit',
     'subtitle': 'Movie · 2026', 'media_type': 'movie', 'year': '2026',
     'overview': 'A research crew follows a silent signal beyond the mapped solar system.',
     'genre': 'Science fiction', 'rating': 7.8, 'runtime': 112, 'artwork_provider': 'Simulation',
     'color': '#506b9e', 'size': (400, 600)},
    {'id': 'tv', 'label': 'Apple TV · simulated', 'title': 'Across the Islands',
     'subtitle': 'Season 2 · Episode 7', 'media_type': 'tv', 'series_title': 'Across the Islands',
     'season': 2, 'episode': 7, 'episode_title': 'The Northern Route',
     'overview': 'The crew takes a difficult route through the northern archipelago.', 'artwork_provider': 'Simulation',
     'color': '#408779', 'size': (400, 600)},
]


def original_image(source_id):
    source = next(s for s in SOURCES if s['id'] == source_id)
    image = Image.new('RGB', source['size'], source['color'])
    draw = ImageDraw.Draw(image)
    w, h = image.size
    draw.ellipse((w*.15, h*.12, w*.85, h*.65), fill='#dfbf85')
    draw.polygon([(0, h), (0, h*.8), (w*.55, h*.4), (w, h*.7), (w, h)], fill='#192b3d')
    draw.text((24, h-45), source_id.upper() + ' / DEMO ARTWORK', fill='white')
    return image


@lru_cache(maxsize=3)
def original_artwork(source_id):
    output = io.BytesIO()
    original_image(source_id).save(output, format='PNG')
    return output.getvalue()


@lru_cache(maxsize=12)
def artwork(source_id, width, height):
    output = io.BytesIO()
    fit_artwork(original_image(source_id), (width, height)).save(output, format='PNG')
    return output.getvalue()


def _ha_entities(settings, domain):
    config = settings['connections']['home_assistant']
    try:
        response = requests.get(config['url'].rstrip('/') + '/api/states',
                                headers={'Authorization': 'Bearer ' + config.get('token', '')}, timeout=8)
        response.raise_for_status()
        states = response.json()
        if not isinstance(states, list):
            raise ValueError('Invalid states')
        entities = [{'entity': state['entity_id'],
                     'label': str((state.get('attributes') or {}).get('friendly_name') or state['entity_id']),
                     'available': state.get('state') not in ('unknown', 'unavailable')}
                    for state in states if state.get('entity_id', '').startswith(domain + '.')]
        return sorted(entities, key=lambda item: (not item['available'], item['label'].casefold(), item['entity']))
    except (requests.RequestException, OSError, ValueError, TypeError, AttributeError, KeyError):
        raise RuntimeError('Home Assistant entities could not be loaded. Check the saved connection and try again.') from None


def _weather_entities(settings):
    return _ha_entities(settings, 'weather')


def _media_players(settings):
    config = settings['connections']['home_assistant']
    try:
        response = requests.get(config['url'].rstrip('/') + '/api/states',
                                headers={'Authorization': 'Bearer ' + config.get('token', '')}, timeout=8)
        response.raise_for_status()
        states = response.json()
        if not isinstance(states, list):
            raise ValueError('Invalid states')
        players = []
        for state in states:
            entity = state.get('entity_id', '')
            if not entity.startswith('media_player.'):
                continue
            attributes = state.get('attributes') or {}
            players.append({'entity': entity, 'label': str(attributes.get('friendly_name') or entity),
                            'available': state.get('state') not in ('unavailable', 'unknown')})
        return sorted(players, key=lambda item: (not item['available'], item['label'].casefold(), item['entity']))
    except (requests.RequestException, OSError, ValueError, TypeError, AttributeError):
        raise RuntimeError('Home Assistant media players could not be loaded. Check the connection and try again.') from None


def _test_connection(settings, target):
    connections = settings['connections']
    if target == 'home_assistant':
        config = connections[target]
        response = requests.get(config['url'].rstrip('/') + '/api/',
                                headers={'Authorization': 'Bearer ' + config.get('token', '')}, timeout=8)
        response.raise_for_status()
    elif target == 'mqtt':
        config = connections[target]
        connected = threading.Event()
        outcome = []
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='media-wall-test-' + secrets.token_hex(8))
        client.username_pw_set(config.get('username'), config.get('password'))
        # Paho 2.x supplies a ReasonCode object here.  It compares to the
        # numeric success code, but intentionally cannot be coerced with int().
        client.on_connect = lambda client, userdata, flags, reason, properties: (outcome.append(reason == 0), connected.set())
        client.connect(config['host'], int(config.get('port', 1883)), 10)
        client.loop_start()
        try:
            if not connected.wait(8) or outcome != [True]:
                raise RuntimeError('MQTT authentication failed')
        finally:
            client.disconnect()
            client.loop_stop()
    elif target == 'plex':
        config = connections[target]
        if not config.get('server_url') or not config.get('token'):
            raise RuntimeError('Plex is not configured')
        response = requests.get(config['server_url'].rstrip('/') + '/identity',
                                headers={'X-Plex-Token': config['token'], 'Accept': 'application/json'}, timeout=8)
        response.raise_for_status()
    elif target == 'tmdb':
        token = connections[target].get('token')
        if not token:
            raise RuntimeError('TMDB is not configured')
        response = requests.get('https://api.themoviedb.org/3/configuration',
                                headers={'Authorization': 'Bearer ' + token}, timeout=8)
        response.raise_for_status()
    else:
        raise ValueError('Unknown connection')


class PreviewHandler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, status, content=b'', kind='text/plain; charset=utf-8', headers=None):
        if isinstance(content, str):
            content = content.encode('utf-8')
        self.send_response(status)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(content)))
        self.send_header('Cache-Control', (headers or {}).get('Cache-Control', 'no-store'))
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('X-Frame-Options', 'DENY')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('Content-Security-Policy', (headers or {}).get('Content-Security-Policy') or "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'; form-action 'self'")
        for key, value in (headers or {}).items():
            if key not in ('Content-Security-Policy', 'Cache-Control'): self.send_header(key, value)
        self.end_headers()
        self.wfile.write(content)

    def reply_json(self, status, value, headers=None):
        self.reply(status, json.dumps(value, ensure_ascii=False).encode('utf-8'),
                   'application/json; charset=utf-8', headers)

    def reply_installer(self, path):
        # Keep a bundled desktop runtime out of the service's in-memory buffers.
        with path.open('rb') as content:
            self.send_response(200)
            self.send_header('Content-Type', 'application/octet-stream')
            self.send_header('Content-Length', str(os.fstat(content.fileno()).st_size))
            self.send_header('Content-Disposition', 'attachment; filename="MediaWallDisplay-Setup.exe"')
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('Referrer-Policy', 'no-referrer')
            self.end_headers()
            shutil.copyfileobj(content, self.wfile, 64 * 1024)

    def backup_transfer_allowed(self):
        return self.local_or_https_proxy('MEDIA_WALL_BACKUP_TLS_PROXY')

    def local_or_https_proxy(self, proxy_setting):
        if not self.server.auth_required or self.client_address[0] not in ('127.0.0.1', '::1'):
            return False
        host = urlsplit('//' + self.headers.get('Host', '')).hostname
        if host in ('localhost', '127.0.0.1', '::1') and not self.headers.get('X-Forwarded-Proto'):
            return True
        return (os.environ.get(proxy_setting) == '1'
                and self.headers.get('X-Forwarded-Proto') == 'https')

    def backup_download(self, identifier):
        if not self.backup_transfer_allowed():
            self.reply_json(403, {'error': 'Open maintenance through a local SSH tunnel or HTTPS gateway.'})
            return
        try:
            with maintenance.transfer_socket() as connection, connection.makefile('rb') as stream:
                connection.sendall(json.dumps({'action': 'download', 'id': identifier}).encode() + b'\n')
                reply = maintenance.transfer_reply(stream)
                self.send_response(200)
                self.send_header('Content-Type', 'application/octet-stream')
                self.send_header('Content-Length', str(reply['size']))
                self.send_header('Content-Disposition', 'attachment; filename="' + reply['filename'] + '"')
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                self.end_headers()
                try:
                    shutil.copyfileobj(stream, self.wfile, maintenance.TRANSFER_CHUNK)
                except OSError:
                    self.close_connection = True
        except (OSError, ValueError, KeyError) as error:
            self.reply_json(400, {'error': str(error) if isinstance(error, ValueError) else 'Backup download unavailable.'})

    def backup_upload(self):
        self.close_connection = True
        if not self.require_csrf():
            return
        if not self.backup_transfer_allowed():
            self.reply_json(403, {'error': 'Open maintenance through a local SSH tunnel or HTTPS gateway.'})
            return
        try:
            size = int(self.headers.get('Content-Length', '0'))
            if size <= 0 or self.headers.get('Transfer-Encoding'):
                raise ValueError('Choose a complete backup file.')
            with maintenance.transfer_socket() as connection, connection.makefile('rb') as stream:
                connection.sendall(json.dumps({'action': 'upload', 'size': size}).encode() + b'\n')
                maintenance.transfer_reply(stream)
                remaining = size
                self.connection.settimeout(60)
                while remaining:
                    block = self.rfile.read(min(remaining, maintenance.TRANSFER_CHUNK))
                    if not block:
                        raise ValueError('The upload was incomplete.')
                    connection.sendall(block)
                    remaining -= len(block)
                self.reply_json(201, maintenance.transfer_reply(stream), {'Cache-Control': 'no-store'})
        except (OSError, ValueError, KeyError) as error:
            self.reply_json(400, {'error': str(error) if isinstance(error, ValueError) else 'Backup upload unavailable.'})

    def redirect(self, path):
        self.reply(303, b'', headers={'Location': path})

    def body_json(self, maximum=128 * 1024):
        try:
            length = int(self.headers.get('Content-Length', '0'))
        except ValueError as error:
            raise ValueError('Invalid request') from error
        if length < 0 or length > maximum:
            raise ValueError('Request is too large')
        try:
            value = json.loads(self.rfile.read(length) or b'{}')
            if not isinstance(value, dict):
                raise ValueError('JSON request must be an object')
            return value
        except (ValueError, UnicodeDecodeError) as error:
            raise ValueError('Invalid JSON') from error

    def session_id(self):
        jar = cookies.SimpleCookie(self.headers.get('Cookie', ''))
        return jar['esp32_session'].value if 'esp32_session' in jar else ''

    def session(self):
        if not self.server.auth_required:
            return {'username': 'test', 'csrf': 'test'}
        return self.server.sessions.get(self.session_id())

    def require_auth(self):
        session = self.session()
        if not session:
            self.reply_json(401, {'error': 'Authentication required'})
            return None
        return session

    def require_csrf(self):
        session = self.require_auth()
        if not session:
            return None
        if self.server.auth_required and not secrets_compare(self.headers.get('X-CSRF-Token'), session['csrf']):
            self.reply_json(403, {'error': 'Invalid CSRF token'})
            return None
        return session

    def require_logo_key_transport(self):
        if self.local_or_https_proxy('MEDIA_WALL_API_KEYS_TLS_PROXY'):
            return True
        self.reply_json(403, {'error': 'Use loopback, an SSH tunnel, or the configured HTTPS gateway'})
        return False

    def require_logo_key(self):
        if not self.require_logo_key_transport():
            return False
        token = self.headers.get('Authorization', '').partition(' ')[2]
        if self.server.logo_api_keys.allows(token):
            return True
        self.reply_json(401, {'error': 'Invalid or expired API key'})
        return False

    def _static(self, name, kind):
        data = Path(__file__).with_name(name).read_bytes()
        if b'{{SITE_NAV}}' in data:
            settings = self.server.settings.snapshot() if self.server.settings else None
            needs_setup = settings is not None and onboarding_required(settings)
            section = {
                'preview.html': 'preview', 'setup.html': 'manage', 'recently-played.html': 'preview',
                'maintenance.html': 'maintenance', 'settings.html': 'maintenance',
            }[name]
            query = parse_qs(urlsplit(self.path).query)
            simulation = query.get('mode') == ['simulation']
            sections = (
                ('preview', '/', 'Media preview'),
                ('manage', '/setup?tab=base', 'Manage'),
                ('maintenance', '/maintenance', 'Maintenance'),
            )
            primary = []
            for key, url, label in sections:
                current = ' aria-current="true"' if key == section else ''
                restriction = ' data-requires-setup' if key == 'preview' else ''
                hidden = ' hidden' if restriction and needs_setup else ''
                primary.append(f'<a href="{url}"{current}{restriction}{hidden}>{label}</a>')

            if section == 'manage':
                active = progress(settings)['active_tab'] if settings is not None else 'base'
                destinations = (
                    ('base', '/setup?tab=base', 'Home defaults'),
                    ('connections', '/setup?tab=connections', 'Connections'),
                    ('organize', '/setup?tab=organize', 'Homes &amp; rooms'),
                    ('displays', '/setup?tab=displays', 'Displays'),
                )
            elif section == 'preview':
                active = 'history' if name == 'recently-played.html' else 'simulation' if simulation else 'live'
                destinations = (('live', '/', 'Live preview'), ('simulation', '/?mode=simulation', 'Simulation'),
                                ('history', '/recently-played', 'Recently played'))
                data = data.replace(b'{{SIMULATION_SELECTED}}', b' selected' if simulation else b'')
            else:
                active = name
                destinations = (
                    ('maintenance.html', '/maintenance', 'Backups &amp; updates'),
                    ('settings.html', '/admin', 'Advanced settings'),
                )
            secondary = []
            for key, url, label in destinations:
                if needs_setup and key == 'settings.html':
                    continue
                current = ' aria-current="page"' if key == active else ''
                tab = f' id="tab-{key}"' if section == 'manage' else ''
                secondary.append(f'<a href="{url}"{tab}{current}>{label}</a>')
            submenu = '<nav class="site-nav-secondary" aria-label="Section pages">' + ''.join(secondary) + '</nav>'
            data = data.replace(b'{{SITE_NAV}}', ''.join(primary).encode('utf-8'))
            data = data.replace(b'{{SITE_SUBNAV}}', submenu.encode('utf-8'))
        if name in ('settings.html', 'setup.html'):
            from zoneinfo import ZoneInfo
            year = str(datetime.now(ZoneInfo('Europe/Stockholm')).year)
            data = data.decode('utf-8').replace('{{PROJECT_YEAR}}', year).replace(
                '{{PROJECT_VERSION}}', escape(VERSION)).replace('{{PROJECT_BUILD_DATE}}', escape(BUILD_DATE)).encode('utf-8')
        self.reply(200, data, kind)

    def wall_display(self, display_id, token=None):
        if not self.server.settings:
            return None
        display = next((item for item in self.server.settings.snapshot()['displays']
                        if item.get('id') == display_id), None)
        if display is None:
            return None
        jar = cookies.SimpleCookie(self.headers.get('Cookie', ''))
        stored = jar.get('wall_' + display_id)
        candidate = token if token is not None else (stored.value if stored else '')
        return display if secrets.compare_digest(candidate.encode('utf-8'), display['web_token'].encode('utf-8')) else None

    def wall_sources(self, display):
        snapshot = self.server.live_state.snapshot()
        assigned = display.get('source_ids')
        snapshot['sources'] = [source for source in snapshot['sources']
                               if assigned is None or source['id'] in assigned]
        return snapshot

    def presentation(self, display=None):
        config = self.server.settings.effective_config() if self.server.settings else {}
        return {**timings(config), 'modules': ['media', 'watercan'] if display_feature_enabled(display, 'plants') else ['media'],
                'weather_enabled': display_feature_enabled(display, 'weather'),
                'display_id': display.get('id') if display else None}

    def configured_display(self, display_id):
        displays = self.server.settings.snapshot()['displays'] if self.server.settings else []
        return next((d for d in displays if d.get('id') == display_id), None)

    def weather_reply(self, display):
        entity = display.get('idle_weather_entity')
        if not display_feature_enabled(display, 'weather'):
            self.reply_json(403, {'error': 'Weather is disabled for this display'})
            return
        prefs = self.server.settings.snapshot().get('weather', {'language': 'sv', 'clock_format': '24h'})
        prefs.update(clock_timezone=display.get('clock_timezone', 'Europe/Stockholm'))
        if display.get('weather_timezone'):
            prefs['forecast_timezone'] = display['weather_timezone']
        from service.weather import snow_days
        data = self.server.live_state.weather.snapshot(entity)
        data['snow_by_date'] = snow_days(data.get('hourly', []), prefs.get('forecast_timezone') or data.get('timezone') or 'Europe/Stockholm')
        self.reply_json(200, {'data': data,
                             'settings': prefs, 'location': display.get('weather_location_name', '')})

    def _preview(self, query):
        kind = query.get('kind', ['simulation'])[0]
        display = None
        if kind == 'live':
            display_id = query.get('display_id', [''])[0]
            display = self.configured_display(display_id) if display_id else None
            if display_id and not display:
                self.reply_json(404, {'error': 'Display was removed'})
                return
            snapshot = self.wall_sources(display) if display else self.server.live_state.snapshot()
            selected = select_source(snapshot['sources'], query.get('selected', [None])[0], query.get('next') == ['1'])
            self.reply_json(200, {**snapshot, **self.presentation(display), 'selected': selected, 'kind': 'live'})
            return
        sources = [] if query.get('scenario') == ['idle'] else SOURCES
        selected = select_source(sources, query.get('selected', [None])[0], query.get('next') == ['1'])
        self.reply_json(200, {**self.presentation(), 'sources': sources, 'selected': selected, 'kind': 'simulation',
                              'stale': False, 'updated_at': int(time.time())})

    def _artwork(self, query, resized):
        source_id = query.get('source', [''])[0]
        kind = query.get('kind', ['simulation'])[0]
        size = None
        if resized:
            width, height = int(query.get('width', ['480'])[0]), int(query.get('height', ['800'])[0])
            if not (240 <= width <= 2560 and 240 <= height <= 2560):
                raise ValueError('Invalid dimensions')
            size = (width, height)
        if kind == 'live':
            data = self.server.live_state.image(source_id, size)
            if not data:
                self.reply(404, b'Artwork unavailable')
                return
        else:
            if source_id not in {source['id'] for source in SOURCES}:
                raise ValueError('Unknown source')
            data = artwork(source_id, *size) if size else original_artwork(source_id)
        self.reply(200, data, 'image/png')

    def do_GET(self):
        url = urlsplit(self.path)
        query = parse_qs(url.query)
        try:
            parts = url.path.strip('/').split('/')
            if len(parts) == 4 and parts[:2] == ['api', 'companion']:
                # Server-to-server display grant only; Admin sessions cannot widen it.
                authorization = self.headers.get('Authorization', '')
                token = authorization[7:] if authorization.startswith('Bearer ') else ''
                display = self.wall_display(parts[2], token)
                if not display:
                    self.reply_json(403, {'error': 'Display access expired or was replaced'})
                    return
                if parts[3] == 'info':
                    self.reply_json(200, {'protocol': 1, 'service_version': VERSION,
                                         'installation_id': self.server.settings.snapshot()['installation_id'],
                                         'display_id': display['id'], 'display_name': display['name'],
                                         'capabilities': ['media_state', 'media_artwork']})
                    return
                snapshot = self.wall_sources(display)
                if parts[3] == 'state':
                    selected = select_source(snapshot['sources'], query.get('selected', [None])[0], query.get('next') == ['1'])
                    self.reply_json(200, {**snapshot, **self.presentation(display),
                                         'modules': ['media'], 'weather_enabled': False,
                                         'selected': selected, 'display': display['name']})
                    return
                if parts[3] == 'artwork':
                    source_id = query.get('source', [''])[0]
                    if source_id not in {source['id'] for source in snapshot['sources']}:
                        self.reply(404, 'Artwork unavailable')
                        return
                    data = self.server.live_state.image(source_id, (800, 800))
                    self.reply(200, data, 'image/png') if data else self.reply(404, 'Artwork unavailable')
                    return
                self.reply_json(404, {'error': 'Unsupported companion operation'})
                return
            if len(parts) == 3 and parts[:2] == ['wall', 'launch']:
                grant = self.server.launch_codes.consume(parts[2])
                display = self.wall_display(*grant) if grant else None
                if not display:
                    self.reply(403, 'Launch expired. Open the display window again from Admin.')
                    return
                cookie = f"wall_{display['id']}={grant[1]}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000"
                self.reply(303, headers={'Location': '/wall/' + display['id'], 'Set-Cookie': cookie})
                return
            if url.path == '/downloads/MediaWallDisplay-Setup.exe':
                if not self.require_auth():
                    return
                versions = parse_qs(url.query, keep_blank_values=True).get('version', [])
                installer, _ = maintenance.viewer_installer(versions[0] if len(versions) == 1 else None)
                if len(versions) > 1:
                    installer = None
                if installer is None:
                    self.reply(404, 'Desktop installer unavailable. Use Open in browser for now.')
                else:
                    self.reply_installer(installer)
                return
            if len(parts) == 4 and parts[:2] == ['wall', 'pair']:
                display = self.wall_display(parts[2], parts[3])
                if not display:
                    self.reply(403, 'Display link is invalid or was replaced')
                    return
                cookie = f"wall_{display['id']}={parts[3]}; Path=/; HttpOnly; SameSite=Strict; Max-Age=31536000"
                self.reply(303, b'', headers={'Location': '/wall/' + display['id'], 'Set-Cookie': cookie})
                return
            if len(parts) == 2 and parts[0] == 'wall':
                if not self.wall_display(parts[1]):
                    self.reply(403, 'This display link needs to be opened again')
                    return
                self._static('wall.html', 'text/html; charset=utf-8')
                return
            if len(parts) == 2 and parts[0] == 'app-icons':
                allowed = {'favicon.ico', 'icon-16.png', 'icon-32.png', 'icon-180.png', 'icon-192.png', 'icon-512.png'}
                if parts[1] not in allowed:
                    self.reply(404, 'Not found')
                    return
                path = Path(__file__).with_name('app_icons') / parts[1]
                self.reply(200, path.read_bytes(), 'image/vnd.microsoft.icon' if path.suffix == '.ico' else 'image/png',
                           {'Cache-Control': 'public, max-age=86400'})
                return
            if url.path == '/display-menu.js':
                script = 'globalThis.MediaWallMenuSpec=' + json.dumps(SPEC) + ';\n'
                script += Path(__file__).with_name('display-menu.js').read_text(encoding='utf-8')
                self.reply(200, script, 'text/javascript; charset=utf-8')
                return
            if url.path == '/display-menu.css':
                self._static('display-menu.css', 'text/css; charset=utf-8')
                return
            if url.path == '/display-gear.svg':
                from service.menu_assets import gear_svg
                self.reply(200, gear_svg(), 'image/svg+xml', {'Cache-Control': 'public, max-age=86400'})
                return
            if url.path in ('/wall.js', '/renderer.js', '/wall.css', '/watercan.js', '/watercan.css', '/timing-client.js', '/weather.js', '/weather.css'):
                self._static(url.path[1:], 'text/javascript; charset=utf-8' if url.path.endswith('.js') else 'text/css; charset=utf-8')
                return
            if len(parts)==3 and parts[0]=='weather-icons' and parts[1] in ('animated','static'):
                if not re.fullmatch(r'[a-z0-9-]+\.svg',parts[2]):
                    self.reply(404,'Not found'); return
                path=Path(__file__).with_name('weather_icons')/parts[1]/parts[2]
                if not path.is_file(): self.reply(404,'Not found'); return
                self.reply(200,path.read_bytes(),'image/svg+xml',{'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; sandbox"})
                return
            if len(parts) == 4 and parts[:2] == ['api', 'wall']:
                display = self.wall_display(parts[2])
                if not display:
                    self.reply_json(403, {'error': 'Display access expired or was replaced'})
                    return
                snapshot = self.wall_sources(display)
                if parts[3] == 'state':
                    selected = select_source(snapshot['sources'], query.get('selected', [None])[0], query.get('next') == ['1'])
                    self.reply_json(200, {**snapshot, **self.presentation(display), 'selected': selected, 'display': display['name']})
                    return
                if parts[3]=='weather':
                    self.weather_reply(display)
                    return
                if parts[3] in ('watercan', 'plant-thumbnail'):
                    if not display_feature_enabled(display, 'plants'):
                        self.reply_json(403, {'error': 'Watercan is disabled for this display'})
                        return
                    self.watercan_reply(parts[3] == 'plant-thumbnail', query)
                    return
                if parts[3] == 'artwork':
                    source_id = query.get('source', [''])[0]
                    if source_id not in {source['id'] for source in snapshot['sources']}:
                        self.reply(404, 'Artwork unavailable')
                        return
                    data = self.server.live_state.image(source_id)
                    self.reply(200, data, 'image/png') if data else self.reply(404, 'Artwork unavailable')
                    return
                self.reply(404, 'Not found')
                return
            if url.path == '/api/auth/status':
                session = self.session()
                self.reply_json(200, {'service_version': VERSION,
                                      'setup_required': self.server.settings.setup_required() if self.server.settings else False,
                                      'onboarding_required': onboarding_required(self.server.settings.snapshot()) if self.server.settings else False,
                                      **({'desktop_installer_available': maintenance.viewer_installer()[0] is not None} if session else {}),
                                      'authenticated': bool(session), 'csrf': session.get('csrf') if session else None})
                return
            if url.path in ('/login', '/auth.js', '/auth.css'):
                name, kind = {'/login': ('auth.html', 'text/html; charset=utf-8'),
                              '/auth.js': ('auth.js', 'text/javascript; charset=utf-8'),
                              '/auth.css': ('auth.css', 'text/css; charset=utf-8')}[url.path]
                self._static(name, kind)
                return
            session = self.session()
            logo_request = url.path in ('/api/channel-logos', '/api/channel-logos/image')
            if logo_request and self.headers.get('Authorization', '').startswith('Bearer '):
                if not self.require_logo_key():
                    return
            elif self.server.auth_required and not session:
                navigation = (self.headers.get('Sec-Fetch-Mode') == 'navigate'
                              or 'text/html' in self.headers.get('Accept', ''))
                if url.path in ('/api/artwork/original', '/api/artwork') and navigation:
                    self.redirect('/login?next=' + quote(url.path + ('?' + url.query if url.query else ''), safe=''))
                elif url.path.startswith('/api/'):
                    self.reply_json(401, {'error': 'Authentication required'})
                else:
                    self.redirect('/login')
                return
            if url.path == '/site-nav.css':
                self._static('site-nav.css', 'text/css; charset=utf-8')
                return
            if self.server.history and url.path == '/api/playback-history':
                try:
                    entry_id = parse_qs(url.query).get('image', [''])[0]
                    if entry_id:
                        image = self.server.history.image(entry_id)
                        self.reply(200, image, 'image/jpeg') if image else self.reply(404, 'Artwork unavailable')
                    else:
                        self.reply_json(200, self.server.history.listing())
                except (OSError, sqlite3.Error):
                    self.reply_json(503, {'error': 'Recently played is temporarily unavailable'})
                return
            if self.server.history and url.path in ('/recently-played', '/recently-played.js', '/recently-played.css'):
                name, mime = {
                    '/recently-played': ('recently-played.html', 'text/html; charset=utf-8'),
                    '/recently-played.js': ('recently-played.js', 'text/javascript; charset=utf-8'),
                    '/recently-played.css': ('recently-played.css', 'text/css; charset=utf-8'),
                }[url.path]
                if url.path == '/recently-played' and onboarding_required(self.server.settings.snapshot()):
                    self.redirect('/setup')
                else:
                    self._static(name, mime)
                return
            if url.path == '/api/maintenance':
                status = maintenance.status()
                installer, version = maintenance.viewer_installer()
                self.reply_json(200, {**status, 'backup_transfer_allowed': self.backup_transfer_allowed(),
                                      'viewer_installer_available': installer is not None, 'viewer_version': version,
                                      'viewer_versions': list(maintenance.viewer_installers())})
                return
            if url.path == '/api/maintenance/backup':
                self.backup_download(parse_qs(url.query).get('id', [''])[0])
                return
            if url.path in ('/maintenance', '/maintenance.js', '/maintenance.css'):
                name = 'maintenance.html' if url.path == '/maintenance' else url.path[1:]
                self._static(name, 'text/html; charset=utf-8' if name.endswith('.html') else 'text/javascript; charset=utf-8' if name.endswith('.js') else 'text/css; charset=utf-8')
                return
            if url.path in ('/', '/admin') and self.server.settings and onboarding_required(self.server.settings.snapshot()):
                self.redirect('/setup')
                return
            if url.path in ('/setup', '/setup.js', '/setup.css', '/setup-preview.css', '/device-picker.js', '/channel-logos.js', '/screen-setup.js', '/project-footer.css', '/screen-extras.js', '/screen-extras.css'):
                name = 'setup.html' if url.path == '/setup' else url.path[1:]
                self._static(name, 'text/html; charset=utf-8' if name.endswith('.html') else 'text/javascript; charset=utf-8' if name.endswith('.js') else 'text/css; charset=utf-8')
                return
            if url.path == '/api/admin/api-keys' and self.server.logo_api_keys:
                try:
                    ssh_host = SSH_HOST_PATH.read_text(encoding='ascii').strip()
                except (OSError, UnicodeError):
                    ssh_host = ''
                if not re.fullmatch(r'[A-Za-z0-9](?:[A-Za-z0-9.-]{0,251}[A-Za-z0-9])?', ssh_host):
                    ssh_host = None
                self.reply_json(200, {'keys': self.server.logo_api_keys.listing(), 'ssh_host': ssh_host})
                return
            if url.path == '/api/channel-logos':
                known = {('app_name', name): {'kind': 'app_name', 'value': name, 'label': name}
                         for name in ('TV4', 'TV4 Play', 'SVT', 'SVT Play')}
                for snapshot in (self.server.live_state.snapshot(), self.server.onboarding_preview_state.snapshot()):
                    for source in snapshot['sources']:
                        for kind in ('app_name', 'app_id', 'channel'):
                            value = source.get(kind)
                            if isinstance(value, str) and value.strip():
                                known[(kind, value)] = {'kind': kind, 'value': value, 'label': value}
                self.reply_json(200, {'logos': self.server.channel_logos.public(), 'identities': list(known.values())})
                return
            if url.path == '/api/onboarding':
                self.reply_json(200, public_progress(self.server.settings))
                return
            if url.path == '/api/onboarding/viewer-template':
                template = Path(__file__).with_name('wall.html').read_text(encoding='utf-8').split('<body>', 1)[1].split('</body>', 1)[0]
                self.reply(200, template, 'text/html; charset=utf-8')
                return
            if url.path == '/api/channel-logos/image':
                data = self.server.channel_logos.image(query.get('id', [''])[0],
                                                       preview=query.get('preview') == ['1'])
                mime = 'image/png' if data and data.startswith(b'\x89PNG\r\n\x1a\n') else 'image/jpeg'
                self.reply(200, data, mime) if data else self.reply(404, 'Logo unavailable')
                return
            if url.path == '/api/onboarding/artwork':
                data = self.server.onboarding_preview_state.image(query.get('source', [''])[0])
                self.reply(200, data, 'image/png') if data else self.reply(404, 'Artwork unavailable')
                return
            if url.path == '/api/onboarding/playback/artwork':
                try:
                    data = self.server.playback_probe.artwork(self.server.settings, query.get('entity', [''])[0])
                except (requests.RequestException, OSError, ValueError):
                    data = None
                self.reply(200, data, 'image/png') if data else self.reply(404, 'Artwork unavailable')
                return
            if url.path == '/api/settings/weather-entities':
                try:
                    self.reply_json(200, {'weather': _weather_entities(self.server.settings.snapshot())})
                except RuntimeError as error:
                    self.reply_json(502, {'error': str(error)})
                return
            if url.path in ('/api/onboarding/extras', '/api/settings/extras'):
                if url.path == '/api/onboarding/extras' and not progress(self.server.settings.snapshot())['completed']:
                    raise ValueError('Finish your media display before adding extras')
                try:
                    settings = self.server.settings.snapshot()
                    self.reply_json(200, {'weather': _ha_entities(settings, 'weather'),
                                          'plants': _ha_entities(settings, 'plant')})
                except RuntimeError as error:
                    self.reply_json(502, {'error': str(error)})
                return
            if url.path in ('/', '/preview.js', '/preview-update.js', '/preview.css'):
                name, kind = {'/': ('preview.html', 'text/html; charset=utf-8'),
                              '/preview.js': ('preview.js', 'text/javascript; charset=utf-8'),
                              '/preview-update.js': ('preview-update.js', 'text/javascript; charset=utf-8'),
                              '/preview.css': ('preview.css', 'text/css; charset=utf-8')}[url.path]
                self._static(name, kind)
            elif url.path in ('/admin', '/settings.js', '/tmdb-logo.svg', '/timing-admin.js'):
                name, kind = {'/admin': ('settings.html', 'text/html; charset=utf-8'),
                              '/settings.js': ('settings.js', 'text/javascript; charset=utf-8'),
                              '/timing-admin.js': ('timing-admin.js', 'text/javascript; charset=utf-8'),
                              '/tmdb-logo.svg': ('tmdb-logo.svg', 'image/svg+xml')}[url.path]
                self._static(name, kind)
            elif url.path == '/api/displays/status':
                ids = {display['id'] for display in self.server.settings.snapshot()['displays']}
                self.reply_json(200, {key: value for key, value in self.server.live_state.display_statuses().items() if key in ids})
            elif url.path == '/api/timings':
                self.reply_json(200, {'records': self.server.timing_log.recent(int(query.get('limit', ['200'])[0]), query.get('category', ['all'])[0]), 'retention_bytes': TimingLog.MAX_BYTES * (TimingLog.BACKUPS + 1)})
            elif url.path == '/api/settings':
                self.reply_json(200, self.server.settings.public())
            elif url.path == '/api/weather':
                display = self.configured_display(query.get('display_id', [''])[0])
                if not display:
                    self.reply_json(404, {'error': 'Display was removed'})
                else:
                    self.weather_reply(display)
            elif url.path in ('/api/watercan', '/api/watercan/thumbnail'):
                self.watercan_reply(url.path.endswith('/thumbnail'), query)
            elif len(parts) == 4 and parts[:3] == ['api', 'displays', parts[2]] and parts[3] == 'link':
                self.reply(404, 'Use POST for display links')
            elif url.path == '/api/panels':
                displays = self.server.settings.effective_config()['displays'] if self.server.settings else self.server.displays
                displays = [display for display in displays if display.get('type', 'esp32') == 'esp32']
                self.reply_json(200, [{'id': str(i), 'name': d['name']} for i, d in enumerate(displays)])
            elif url.path == '/api/panel-capture':
                displays = self.server.settings.effective_config()['displays'] if self.server.settings else self.server.displays
                displays = [display for display in displays if display.get('type', 'esp32') == 'esp32']
                index = int(query.get('panel', ['-1'])[0])
                if not 0 <= index < len(displays):
                    raise ValueError('Invalid panel')
                if not self.server.capture_lock.acquire(blocking=False):
                    self.reply(429, b'A capture is already in progress')
                    return
                try:
                    endpoint = displays[index]['url'].rstrip('/') + '/screenshot?q=0'
                    with requests.get(endpoint, timeout=(5, 20), stream=True, allow_redirects=False) as response:
                        if response.status_code != 200:
                            raise ValueError('Panel capture failed')
                        content = bytearray()
                        for chunk in response.iter_content(65536):
                            content.extend(chunk)
                            if len(content) > 16 * 1024 * 1024:
                                raise ValueError('Capture too large')
                    with Image.open(io.BytesIO(content)) as capture:
                        if capture.width * capture.height > 2560 * 2560:
                            raise ValueError('Capture too large')
                        output = io.BytesIO()
                        capture.convert('RGB').save(output, format='PNG')
                    self.reply(200, output.getvalue(), 'image/png')
                except (requests.RequestException, OSError, ValueError):
                    self.reply(502, b'Panel unavailable or screenshot invalid. Try again.')
                finally:
                    self.server.capture_lock.release()
            elif url.path == '/api/preview':
                self._preview(query)
            elif url.path == '/api/artwork/original':
                self._artwork(query, False)
            elif url.path == '/api/artwork':
                self._artwork(query, True)
            else:
                self.reply(404, b'Not found')
        except sqlite3.Error:
            self.reply_json(503, {'error': 'API key storage is temporarily unavailable'})
        except (ValueError, KeyError):
            self.reply(400, b'Invalid request')

    def watercan_reply(self, thumbnail, query):
        state = self.server.live_state.watercan
        if thumbnail:
            data = state.image(query.get('entity', [''])[0])
            if data:
                self.reply(200, data, 'image/png')
            else:
                self.reply(404, 'Plant thumbnail unavailable')
        else:
            self.reply_json(200, state.snapshot())

    def operation_report(self, data, display=None):
        if not isinstance(data, dict):
            raise ValueError('Invalid operation report')
        operation, client = data.get('operation_id'), data.get('client_id')
        if not all(isinstance(value, str) and re.fullmatch(r'[0-9a-f]{32}', value) for value in (operation, client)):
            raise ValueError('Invalid operation identity')
        scope = 'browser:' + (display['id'] if display else 'admin')
        target = scope + ':' + client
        name = display['name'] if display else 'Admin preview'
        tracker = self.server.live_state.operations
        action = data.get('action')
        accepted = False
        if action == 'page_start':
            if display and not display_feature_enabled(display, 'plants'):
                raise ValueError('Watercan is disabled for this display')
            accepted = tracker.page(scope, client, name, 'browser', operation) == operation
        elif action in ('observed', 'selected'):
            if tracker.owns(operation, display.get('source_ids') if display else None):
                accepted = tracker.target(operation, target, name, 'browser')
                if accepted and action == 'selected':
                    tracker.selected(operation, target)
        elif action == 'finish':
            outcome = data.get('outcome')
            seconds = data.get('seconds')
            if outcome not in ('ready', 'degraded', 'cancelled', 'timed_out') or isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or not 0 <= seconds <= 86400:
                raise ValueError('Invalid operation completion')
            hits, misses = data.get('cache_hits', 0), data.get('cache_misses', 0)
            if any(isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= 10000 for value in (hits, misses)):
                raise ValueError('Invalid cache counters')
            preparation = data.get('preparation_seconds', 0)
            if isinstance(preparation, bool) or not isinstance(preparation, (int, float)) or not math.isfinite(preparation) or not 0 <= preparation <= seconds:
                raise ValueError('Invalid preparation duration')
            tracker.submitted(operation, target, hits, misses)
            accepted = tracker.finish(operation, target, outcome, seconds, preparation)
        else:
            raise ValueError('Invalid operation action')
        self.reply_json(200, {'accepted': accepted})

    def do_POST(self):
        url = urlsplit(self.path)
        try:
            if url.path == '/api/maintenance/backup':
                self.backup_upload()
                return
            logo_write = url.path in ('/api/channel-logos/upload', '/api/channel-logos/remove')
            if logo_write:
                if self.headers.get('Authorization', '').startswith('Bearer '):
                    if not self.require_logo_key():
                        return
                elif not self.require_csrf():
                    return
            if url.path.startswith('/api/settings/portable/') and not self.require_csrf():
                return
            if url.path == '/api/maintenance/github-token':
                if not self.require_csrf():
                    return
                if not self.backup_transfer_allowed():
                    self.reply_json(403, {'error': 'Open maintenance through an SSH tunnel or the configured HTTPS gateway.'})
                    return
                status = maintenance.status()
                if not status['available'] or not status.get('github_token_write'):
                    self.reply_json(503, {'error': 'GitHub token entry is unavailable on this host.'})
                    return
                data = self.body_json(2048)
                token = data.get('token')
                if not isinstance(token, str) or not re.fullmatch(r'github_pat_[A-Za-z0-9_]{20,490}', token):
                    raise ValueError('Enter a fine-grained GitHub personal access token.')
                try:
                    with maintenance.transfer_socket() as connection, connection.makefile('rb') as stream:
                        connection.sendall(json.dumps({'action': 'github-token', 'token': token}).encode() + b'\n')
                        maintenance.transfer_reply(stream)
                except OSError:
                    self.reply_json(503, {'error': 'The maintenance worker could not save the GitHub token.'})
                    return
                self.reply_json(200, {'ok': True})
                return
            maximum = {'/api/channel-logos/upload': 3 * 1024 * 1024,
                       '/api/settings/portable/import': settings_transfer.MAX_BYTES}
            data = self.body_json(maximum.get(url.path, 128 * 1024))
            if url.path == '/api/auth/setup':
                origin = self.headers.get('Origin')
                if self.headers.get('Sec-Fetch-Site') not in (None, 'same-origin', 'none') or (origin and (urlsplit(origin).netloc != self.headers.get('Host') or urlsplit(origin).scheme not in ('http', 'https'))):
                    self.reply_json(403, {'error': 'Same-origin request required'})
                    return
                if not self.server.settings or not self.server.settings.setup_required():
                    raise ValueError('Setup is not available')
                self.server.settings.create_admin(data.get('username'), data.get('password'))
                session_id, csrf = self.server.sessions.create(self.server.settings.public()['username'])
                self.reply_json(200, {'ok': True, 'csrf': csrf, 'onboarding_required': True}, {'Set-Cookie': cookie_header(session_id)})
                return
            if url.path == '/api/auth/login':
                if not self.server.settings or not self.server.settings.verify_admin(data.get('username'), data.get('password')):
                    self.reply_json(401, {'error': 'Invalid username or password'})
                    return
                session_id, csrf = self.server.sessions.create(data.get('username'))
                self.reply_json(200, {'ok': True, 'csrf': csrf, 'onboarding_required': onboarding_required(self.server.settings.snapshot())}, {'Set-Cookie': cookie_header(session_id)})
                return
            parts = url.path.strip('/').split('/')
            if len(parts) == 4 and parts[:2] == ['api', 'wall'] and parts[3] in ('timings', 'operations'):
                display = self.wall_display(parts[2])
                if not display:
                    self.reply_json(403, {'error': 'Display access expired or was replaced'})
                    return
                # Reject cross-site submissions; display cookies grant write-only telemetry.
                if self.headers.get('Sec-Fetch-Site') not in (None, 'same-origin'):
                    self.reply_json(403, {'error': 'Same-origin request required'})
                    return
                if parts[3] == 'operations':
                    self.operation_report(data, display)
                    return
                for record in browser_records(data):
                    self.server.timing_log.append(record, origin='browser', display=display['name'])
                self.reply_json(200, {'ok': True})
                return
            session = None if logo_write else self.require_csrf()
            if not logo_write and not session:
                return
            if self.server.logo_api_keys and url.path == '/api/admin/api-keys/create':
                if self.require_logo_key_transport():
                    self.reply_json(201, self.server.logo_api_keys.create(
                        data.get('name'), data.get('expires_in_days')))
                return
            if self.server.logo_api_keys and url.path == '/api/admin/api-keys/revoke':
                self.server.logo_api_keys.revoke(data.get('id'))
                self.reply_json(200, {'ok': True})
                return
            if self.server.history and url.path == '/api/playback-history':
                try:
                    if data.get('action') == 'clear':
                        self.server.history.clear()
                    elif data.get('action') == 'configure' and isinstance(data.get('enabled'), bool):
                        self.server.history.configure(data['enabled'])
                    else:
                        raise ValueError('Choose whether to collect history or clear existing entries')
                    self.reply_json(200, self.server.history.listing())
                except (OSError, sqlite3.Error):
                    self.reply_json(503, {'error': 'Recently played is temporarily unavailable'})
                return
            if url.path == '/api/maintenance':
                self.reply_json(202, maintenance.submit(data))
                return
            if url.path == '/api/channel-logos/upload':
                try:
                    encoded = data.get('image', data.get('jpg', ''))
                    if not isinstance(encoded, str):
                        raise ValueError
                    image = base64.b64decode(encoded, validate=True)
                except (ValueError, binascii.Error):
                    raise ValueError('Choose a valid PNG or JPG image') from None
                record = self.server.channel_logos.upload(data.get('kind'), data.get('value'), image)
                self.reply_json(200, {'id': record['id'], 'ok': True})
                return
            if url.path == '/api/channel-logos/remove':
                self.server.channel_logos.remove(data.get('id'))
                self.reply_json(200, {'ok': True})
                return
            if url.path == '/api/onboarding/preview':
                with self.server.onboarding_preview_lock:
                    self.reply_json(200, preview_media(self.server.settings, self.server.onboarding_preview_state))
                return
            if url.path == '/api/onboarding/playback':
                self.reply_json(200, self.server.playback_probe.scan(self.server.settings))
                return
            if url.path == '/api/onboarding/discover':
                candidate = self.server.settings.candidate_from_public({'connections': data.get('connections', {})})
                _test_connection(candidate, 'home_assistant')
                discovered = discover(candidate)
                with self.server.settings.lock:
                    # Merge only the connection fields, preserving any concurrent progress.
                    candidate = self.server.settings.candidate_from_public({'connections': data.get('connections', {})})
                    self.server.settings.save(candidate)
                    result = merge_discovery(self.server.settings, discovered)
                self.reply_json(200, {**result, 'warning': discovered['warning']})
                return
            if url.path == '/api/onboarding':
                with self.server.display_mutation_lock:
                    previous = self.server.settings.snapshot()
                    result = save_progress(self.server.settings, data, _test_connection)
                    if data.get('action') in ('finish', 'apply'):
                        try:
                            candidate = self.server.settings.snapshot()
                            display = next(d for d in candidate['displays'] if d['id'] == result.get('last_display_id')) if data.get('action') == 'finish' else None
                            if display and display['type'] == 'esp32':
                                _test_connection(candidate, 'mqtt')
                                response = requests.get(display['url'] + '/api/config/gui/', timeout=8)
                                response.raise_for_status()
                            if self.server.on_apply:
                                self.server.on_apply()
                        except Exception:
                            self.server.settings.save(previous)
                            raise
                    self.reply_json(200, result)
                return
            if url.path == '/api/settings/portable/export':
                api_only = data.get('api_only') is True
                include = api_only or data.get('include_credentials') is True
                password = data.get('current_password')
                if include and (not isinstance(password, str)
                                or not self.server.settings.verify_admin(session['username'], password)):
                    self.reply_json(403, {'error': 'Current administrator password is incorrect'})
                    return
                if api_only:
                    document = settings_transfer.export_connections(self.server.settings)
                    if not document['connections']:
                        raise ValueError('No API credentials have been saved.')
                    filename = 'media-wall-api-connections.json'
                else:
                    document = settings_transfer.export_settings(self.server.settings, self.server.channel_logos, include)
                    filename = 'media-wall-portable-settings.json'
                payload = json.dumps(document, ensure_ascii=False).encode('utf-8')
                if len(payload) > settings_transfer.MAX_BYTES - 1024:
                    raise ValueError('Settings and logos exceed the portable export size limit.')
                self.reply(200, payload, 'application/json; charset=utf-8',
                           {'Content-Disposition': f'attachment; filename="{filename}"',
                            'Cache-Control': 'no-store'})
                return
            if url.path == '/api/settings/portable/import':
                if data.get('action') not in ('preview', 'apply'):
                    raise ValueError('Select preview or apply.')
                result = settings_transfer.import_settings(self.server, data.get('document'), data['action'] == 'apply')
                self.reply_json(200, result, {'Cache-Control': 'no-store'})
                return
            if url.path == '/api/settings/backup':
                password = data.get('current_password') if isinstance(data, dict) else None
                if not isinstance(password, str) or not self.server.settings or not self.server.settings.verify_admin(session['username'], password):
                    self.reply_json(403, {'error': 'Current administrator password is incorrect'})
                    return
                saved = self.server.settings.snapshot()
                saved.pop('setup_code_hash', None)
                created = datetime.now(timezone.utc)
                document = {'format': 'media-wall-settings', 'backup_version': 1,
                            'application_version': VERSION, 'created_at': created.isoformat(),
                            'settings': saved}
                filename = 'media-wall-settings-' + created.strftime('%Y%m%d-%H%M%S') + '.json'
                self.reply(200, json.dumps(document, ensure_ascii=False, indent=2).encode('utf-8'),
                           'application/json; charset=utf-8',
                           {'Content-Disposition': 'attachment; filename="' + filename + '"'})
                return
            parts = url.path.strip('/').split('/')
            if url.path == '/api/operations':
                self.operation_report(data)
                return
            if url.path == '/api/timings':
                for record in browser_records(data):
                    self.server.timing_log.append(record, origin='browser')
                self.reply_json(200, {'ok': True})
                return
            if url.path == '/api/displays' or (len(parts) == 4 and parts[:2] == ['api', 'displays'] and parts[3] in ('update', 'delete')):
                self.change_display(parts, data)
                return
            if len(parts) == 4 and parts[:2] == ['api', 'displays'] and parts[3] == 'launch':
                display = next((d for d in self.server.settings.snapshot()['displays'] if d['id'] == parts[2]), None)
                if not display:
                    raise ValueError('Unknown display')
                code = self.server.launch_codes.issue(display)
                self.reply_json(200, {'code': code, 'expires_in': 60})
                return
            if url.path == '/api/service/restart':
                if not self.server.on_apply:
                    self.reply_json(503, {'error': 'Display worker unavailable'})
                    return
                for display in self.server.settings.snapshot()['displays']:
                    if display.get('type', 'esp32') == 'esp32':
                        self.server.live_state.display_status(display['id'], 'applying')
                self.server.on_apply()
                self.reply_json(202, {'ok': True, 'message': 'Display worker restart requested'})
                return
            if len(parts) == 4 and parts[:2] == ['api', 'displays'] and parts[3] == 'reboot':
                display = next((d for d in self.server.settings.snapshot()['displays']
                                if d.get('id') == parts[2] and d.get('type', 'esp32') == 'esp32'), None)
                if display is None:
                    raise ValueError('Unknown ESP32 display')
                if not self.server.on_reboot:
                    self.reply_json(503, {'error': 'Display worker unavailable'})
                    return
                self.server.on_reboot(display['id'])
                self.server.live_state.display_status(display['id'], 'applying')
                self.reply_json(202, {'ok': True, 'message': 'Panel reboot queued'})
                return
            if len(parts) == 4 and parts[:2] == ['api', 'displays'] and parts[3] in ('link', 'replace-link'):
                display_id = parts[2]
                if parts[3] == 'replace-link':
                    token = self.server.settings.rotate_web_token(display_id)
                else:
                    display = next((item for item in self.server.settings.snapshot()['displays']
                                    if item.get('id') == display_id), None)
                    if display is None:
                        raise ValueError('Unknown display')
                    token = display['web_token']
                self.reply_json(200, {'path': f'/wall/pair/{display_id}/{token}'})
                return
            if url.path == '/api/auth/logout':
                self.server.sessions.destroy(self.session_id())
                self.reply_json(200, {'ok': True}, {'Set-Cookie': cookie_header('', 0)})
            elif url.path == '/api/auth/password':
                self.server.settings.change_password(data.get('current_password'), data.get('new_password'))
                self.server.sessions.destroy_all()
                self.reply_json(200, {'ok': True}, {'Set-Cookie': cookie_header('', 0)})
            elif url.path == '/api/settings':
                previous = self.server.settings.snapshot()
                candidate = self.server.settings.candidate_from_public(data)
                old_connections, new_connections = previous['connections'], candidate['connections']
                for target in ('home_assistant', 'mqtt'):
                    if old_connections[target] != new_connections[target] and (target != 'mqtt' or any(d.get('type', 'esp32') == 'esp32' for d in candidate['displays'])):
                        _test_connection(candidate, target)
                old_urls = {display.get('url') for display in previous['displays'] if display.get('type', 'esp32') == 'esp32'}
                for display in candidate['displays']:
                    if display.get('type', 'esp32') == 'esp32' and display['url'] not in old_urls:
                        response = requests.get(display['url'].rstrip('/') + '/api/config/gui/', timeout=8)
                        response.raise_for_status()
                self.server.settings.save(candidate)
                for display in candidate['displays']:
                    if display.get('type', 'esp32') == 'esp32':
                        self.server.live_state.display_status(display['id'], 'applying')
                try:
                    if self.server.on_apply:
                        self.server.on_apply()
                except Exception:
                    self.server.settings.save(previous)
                    raise
                self.reply_json(200, {'ok': True, 'settings': self.server.settings.public()})
            elif url.path == '/api/settings/media-players':
                candidate = self.server.settings.snapshot()
                incoming = data.get('connection', {})
                for key in ('url', 'token'):
                    if incoming.get(key):
                        candidate['connections']['home_assistant'][key] = incoming[key]
                from service.settings import validate_settings
                candidate = validate_settings(candidate)
                self.reply_json(200, {'players': _media_players(candidate)})
            elif url.path == '/api/settings/test':
                candidate = self.server.settings.snapshot()
                incoming = data.get('settings')
                if incoming:
                    from service.settings import validate_settings
                    for name, values in incoming.get('connections', {}).items():
                        if name in candidate['connections']:
                            for key, value in values.items():
                                if value not in (None, ''):
                                    candidate['connections'][name][key] = value
                    candidate = validate_settings(candidate)
                _test_connection(candidate, data.get('target'))
                self.reply_json(200, {'ok': True, 'message': 'Connection successful'})
            elif url.path == '/api/plex/signin/start':
                settings = self.server.settings.snapshot()
                pin = start_plex_signin(settings['connections']['plex']['client_id'])
                nonce = str(pin['id'])
                self.server.pending_plex[nonce] = {'code': pin['code'], 'expires': time.time() + 600}
                self.reply_json(200, {'id': nonce, 'auth_url': pin['auth_url']})
            elif url.path == '/api/plex/signin/status':
                pending = self.server.pending_plex.get(str(data.get('id')))
                if not pending or pending['expires'] < time.time():
                    raise ValueError('Plex sign-in expired')
                settings = self.server.settings.snapshot()
                token = check_plex_signin(settings['connections']['plex']['client_id'], data.get('id'), pending['code'])
                if token:
                    self.server.settings.update_from_public({'connections': {'plex': {'token': token}}})
                    self.server.pending_plex.pop(str(data.get('id')), None)
                    if self.server.on_apply:
                        self.server.on_apply()
                self.reply_json(200, {'connected': bool(token)})
            else:
                self.reply(404, b'Not found')
        except ValueError as error:
            self.reply_json(400, {'error': str(error)})
        except sqlite3.Error:
            self.reply_json(503, {'error': 'API key storage is temporarily unavailable'})
        except (requests.RequestException, OSError, RuntimeError) as error:
            self.reply_json(502, {'error': redacted_error(error)})


    def change_display(self, parts, data):
        """Save a screen without touching unrelated form drafts or Web-only workers."""
        with self.server.display_mutation_lock:
            previous = self.server.settings.snapshot()
            displays = previous['displays']
            old = None
            if len(parts) == 4:
                old = next((d for d in displays if d['id'] == parts[2]), None)
                if old is None:
                    raise ValueError('Unknown display')
            allowed = {'name', 'type', 'node', 'url', 'source_ids', 'preferred_orientation', 'modules', 'plants_enabled', 'weather_enabled', 'idle_weather_entity', 'weather_location_name', 'home_id', 'room_id', 'follow_room', 'target', 'clock_timezone', 'weather_timezone'}
            from service.settings import check_fields
            check_fields(data, allowed, 'display')
            incoming = {k: v for k, v in data.items() if k in allowed}
            if old and parts[3] == 'delete':
                updated = [d for d in displays if d['id'] != old['id']]
            elif old:
                updated = [{**d, **incoming} if d['id'] == old['id'] else d for d in displays]
            else:
                updated = [*displays, incoming]
            candidate = self.server.settings.candidate_from_public({'displays': [self.server.settings._public_display(d) for d in updated]})
            selected = next((d for d in candidate['displays'] if old and d['id'] == old['id']), None) if old else candidate['displays'][-1]
            panel_change = (old or selected)['type'] == 'esp32' and candidate != previous
            if selected and selected['type'] == 'esp32' and (not old or selected['url'] != old['url']):
                response = requests.get(selected['url'] + '/api/config/gui/', timeout=8)
                response.raise_for_status()
            self.server.settings.save(candidate)
            try:
                if panel_change and self.server.on_apply:
                    self.server.on_apply()
            except Exception:
                self.server.settings.save(previous)
                raise
            self.reply_json(200, {'ok': True, 'display': self.server.settings._public_display(selected) if selected else None,
                                  'displays': self.server.settings.public()['displays']})


def secrets_compare(first, second):
    import hmac
    return hmac.compare_digest(str(first), str(second))


def cookie_header(value, max_age=SESSION_LIFETIME):
    parts = [f'esp32_session={value}', 'Path=/', 'HttpOnly', 'SameSite=Strict']
    if max_age is not None:
        parts.append(f'Max-Age={max_age}')
    # Explicit deployment setting; never trust arbitrary forwarded headers.
    if os.environ.get('MEDIA_WALL_SECURE_COOKIE', '').lower() in ('1', 'true'):
        parts.append('Secure')
    return '; '.join(parts)


def redacted_error(error):
    if isinstance(error, requests.Timeout):
        return 'Connection timed out'
    if isinstance(error, requests.RequestException):
        return 'Connection failed; check the address and credentials'
    return str(error) if str(error) in ('Plex is not configured', 'TMDB is not configured', 'MQTT authentication failed') else 'Connection failed; check the address and credentials'


def start_preview(port=8080, host='0.0.0.0', displays=(), settings=None, live_state=None, on_apply=None, on_reboot=None, timing_log=None):
    server = ThreadingHTTPServer((host, port), PreviewHandler)
    server.displays = tuple(displays)
    server.timing_log = timing_log or TimingLog(settings.root if settings else Path(__file__).parent.parent / ".local" / "preview")
    if timing_log is None:
        original_close = server.server_close
        def close_with_log():
            original_close()
            server.timing_log.close()
        server.server_close = close_with_log
    server.settings = settings
    server.channel_logos = ChannelLogos(settings.root if settings else Path(__file__).parent.parent / '.local/preview')
    server.logo_api_keys = LogoAPIKeys(settings.root) if settings else None
    server.auth_required = settings is not None
    server.sessions = SessionManager(data_root=settings.root if settings else None,
                                     admin=(lambda: settings.snapshot().get('admin')) if settings else None)
    server.live_state = live_state or LiveState()
    server.history = (getattr(server.live_state, 'history', None) or PlaybackHistory(settings.root)) if settings else None
    server.onboarding_preview_state = LiveState()
    server.onboarding_preview_lock = threading.Lock()
    server.playback_probe = PlaybackProbe()
    if timing_log is None:
        server.live_state.operations.sink = lambda record: server.timing_log.append(record, origin=record.get('origin', 'service'))
    timing_stop = threading.Event()
    def expire_operations():
        while not timing_stop.wait(1):
            server.live_state.operations.expire()
    threading.Thread(target=expire_operations, daemon=True).start()
    close_server = server.server_close
    def close_operations():
        timing_stop.set()
        server.live_state.operations.cancel_pending()
        close_server()
    server.server_close = close_operations
    server.on_apply = on_apply
    server.on_reboot = on_reboot
    server.pending_plex = {}
    server.capture_lock = threading.Lock()
    server.launch_codes = LaunchCodes()
    server.display_mutation_lock = threading.Lock()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server
