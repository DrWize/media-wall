"""Headless administrator client using the same HTTP API as the web interface."""
from __future__ import annotations

import argparse
import copy
import getpass
import json
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

import requests


class AdminAPIError(RuntimeError):
    pass


class AdminClient:
    def __init__(self, url, timeout=30):
        try:
            parsed = urlsplit(url)
        except ValueError:
            raise AdminAPIError('Invalid server URL') from None
        if timeout <= 0:
            raise AdminAPIError('Timeout must be greater than zero')
        if parsed.scheme not in ('http', 'https') or not parsed.netloc or parsed.username or parsed.password:
            raise AdminAPIError('Server URL must be an HTTP(S) address without embedded credentials')
        if parsed.path not in ('', '/', '/admin', '/login') or parsed.query or parsed.fragment:
            raise AdminAPIError('Use the service root URL, for example http://localhost:8080')
        self.url = f'{parsed.scheme}://{parsed.netloc}'
        self.timeout = timeout
        self.session = requests.Session()
        self.csrf = None

    def request(self, method, path, data=None, binary=False):
        try:
            response = self.session.request(
                method, self.url + path, json=data,
                headers={'X-CSRF-Token': self.csrf} if self.csrf else {},
                timeout=self.timeout, allow_redirects=False)
        except requests.RequestException:
            raise AdminAPIError('Service connection failed; check its address and availability') from None
        if not response.ok or 300 <= response.status_code < 400:
            try:
                message = response.json().get('error', 'API request failed')
            except (ValueError, AttributeError):
                message = 'API request failed'
            raise AdminAPIError(f'HTTP {response.status_code}: {message}')
        if binary:
            return response.content
        try:
            return response.json()
        except ValueError:
            raise AdminAPIError('Service returned an invalid JSON response') from None

    def login(self, username, password):
        result = self.request('POST', '/api/auth/login', {'username': username, 'password': password})
        self.csrf = result['csrf']

    def close(self):
        try:
            if self.csrf:
                self.request('POST', '/api/auth/logout', {})
        finally:
            self.csrf = None
            self.session.close()

    def settings(self):
        return self.request('GET', '/api/settings')

    def apply(self, patch):
        if not isinstance(patch, dict):
            raise AdminAPIError('Settings input must be a JSON object')
        if not patch or not set(patch) <= {'connections', 'sources', 'source', 'source_id', 'display', 'displays', 'weather', 'service', 'plants', 'display_menu'}:
            raise AdminAPIError('Apply accepts connections, sources, source/source_id, display, displays, weather, service, plants, or display_menu')
        return self.request('POST', '/api/settings', patch)

    def upsert_source(self, source):
        if not isinstance(source, dict) or not source.get('id'):
            raise AdminAPIError('Source input needs an id')
        sources = self.settings()['sources']
        existing = next((item for item in sources if item['id'] == source['id']), None)
        if existing is None:
            sources.append(copy.deepcopy(source))
        else:
            for key, value in source.items():
                if key in ('music', 'video') and isinstance(value, dict):
                    previous = existing.get(key) or {}
                    existing[key] = {**previous, **value}
                    if value.get('entity', previous.get('entity')) != previous.get('entity') and 'kind' not in value:
                        existing[key].pop('kind', None)
                else:
                    existing[key] = copy.deepcopy(value)
        return self.apply({'sources': sources})

    def upsert_display(self, display):
        if not isinstance(display, dict) or not display.get('node'):
            raise AdminAPIError('Display input needs a node; use apply with displays to rename a node')
        displays = self.settings()['displays']
        existing = next((item for item in displays if item['node'] == display['node']), None)
        if existing is None:
            displays.append(copy.deepcopy(display))
        else:
            existing.update(copy.deepcopy(display))
        return self.apply({'displays': displays})

    def remove_display(self, node):
        displays = self.settings()['displays']
        remaining = [display for display in displays if display['node'] != node]
        if len(remaining) == len(displays):
            raise AdminAPIError('Unknown display node')
        if not remaining:
            raise AdminAPIError('At least one display is required')
        return self.apply({'displays': remaining})

    def remove_source(self, source_id):
        sources = self.settings()['sources']
        remaining = [source for source in sources if source['id'] != source_id]
        if len(remaining) == len(sources):
            raise AdminAPIError('Unknown media source')
        if not remaining:
            raise AdminAPIError('At least one media source is required')
        return self.apply({'sources': remaining})


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (OSError, ValueError):
        raise AdminAPIError('Could not read valid JSON from the input file') from None


def read_credentials(path):
    """Accept JSON or the existing ignored URL/Username/Password text file."""
    try:
        text = Path(path).read_text(encoding='utf-8-sig')
        json_format = text.lstrip().startswith('{')
        if json_format:
            values = json.loads(text)
        else:
            values = dict(line.split(':', 1) for line in text.splitlines() if ':' in line)
        if not isinstance(values, dict):
            raise ValueError()
        return {str(key).strip().lower(): str(value) if json_format and str(key).lower() == 'password'
                else str(value).strip() for key, value in values.items()}
    except (OSError, ValueError):
        raise AdminAPIError('Could not read the local administrator credentials file') from None


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument('--url', help='Service root URL; defaults to NOWPLAYING_URL or localhost:8080')
    result.add_argument('--credentials-file', help='Local JSON or URL/Username/Password file')
    result.add_argument('--username', help='Administrator name; defaults to NOWPLAYING_USERNAME')
    result.add_argument('--timeout', type=float, default=30)
    commands = result.add_subparsers(dest='command', required=True)
    for name in ('auth-status', 'settings', 'players', 'panels', 'plex-start'):
        commands.add_parser(name)
    test = commands.add_parser('test', help='Test a saved connection or a JSON connection override')
    test.add_argument('target', choices=('home_assistant', 'mqtt', 'plex', 'tmdb'))
    test.add_argument('--file', help='Optional unsaved settings patch containing connections')
    for name in ('apply', 'source-set', 'display-set'):
        command = commands.add_parser(name)
        command.add_argument('file', help='JSON input file')
    commands.add_parser('source-remove').add_argument('id')
    commands.add_parser('display-remove').add_argument('node')
    commands.add_parser('plex-check').add_argument('id')
    preview = commands.add_parser('preview')
    preview.add_argument('--kind', choices=('live', 'simulation'), default='live')
    capture = commands.add_parser('capture')
    capture.add_argument('--panel', type=int, default=0)
    capture.add_argument('--output', required=True, help='PNG destination')
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    client = None
    try:
        credentials = {}
        default_file = Path(__file__).resolve().parents[1] / '.local/admin-credentials.txt'
        if args.credentials_file:
            credentials = read_credentials(args.credentials_file)
        elif not os.environ.get('NOWPLAYING_PASSWORD') and default_file.exists():
            credentials = read_credentials(default_file)
        url = args.url or os.environ.get('NOWPLAYING_URL') or credentials.get('url') or 'http://localhost:8080'
        client = AdminClient(url, args.timeout)
        if args.command == 'auth-status':
            output = client.request('GET', '/api/auth/status')
            output.pop('csrf', None)
        else:
            username = args.username or os.environ.get('NOWPLAYING_USERNAME') or credentials.get('username')
            password = os.environ.get('NOWPLAYING_PASSWORD') or credentials.get('password')
            if (not username or not password) and not sys.stdin.isatty():
                raise AdminAPIError('Supply a credentials file or NOWPLAYING_USERNAME/NOWPLAYING_PASSWORD for automation')
            if not username:
                username = input('Administrator username: ')
            if not password:
                password = getpass.getpass('Administrator password: ')
            client.login(username, password)
            if args.command == 'settings':
                output = client.settings()
            elif args.command == 'players':
                output = client.request('POST', '/api/settings/media-players', {})
            elif args.command == 'test':
                data = {'target': args.target}
                if args.file:
                    data['settings'] = read_json(args.file)
                    if not isinstance(data['settings'], dict) or not isinstance(data['settings'].get('connections'), dict):
                        raise AdminAPIError('Connection test input needs a connections object')
                output = client.request('POST', '/api/settings/test', data)
            elif args.command == 'apply':
                output = client.apply(read_json(args.file))
            elif args.command == 'source-set':
                output = client.upsert_source(read_json(args.file))
            elif args.command == 'source-remove':
                output = client.remove_source(args.id)
            elif args.command == 'display-set':
                display = read_json(args.file)
                if isinstance(display, dict) and display.get('node'):
                    output = client.upsert_display(display)
                else:
                    output = client.apply({'display': display})
            elif args.command == 'display-remove':
                output = client.remove_display(args.node)
            elif args.command == 'panels':
                output = client.request('GET', '/api/panels')
            elif args.command == 'preview':
                output = client.request('GET', '/api/preview?kind=' + args.kind)
            elif args.command == 'capture':
                content = client.request('GET', f'/api/panel-capture?panel={args.panel}', binary=True)
                Path(args.output).write_bytes(content)
                output = {'ok': True, 'output': args.output}
            elif args.command == 'plex-start':
                output = client.request('POST', '/api/plex/signin/start', {})
            elif args.command == 'plex-check':
                output = client.request('POST', '/api/plex/signin/status', {'id': args.id})
        # ASCII-safe JSON also round-trips through Windows native redirection.
        print(json.dumps(output, indent=2))
        return 0
    except (AdminAPIError, OSError, EOFError) as error:
        print(str(error) if isinstance(error, AdminAPIError) else 'Local input/output failed', file=sys.stderr)
        return 1
    finally:
        if client:
            try:
                client.close()
            except AdminAPIError:
                pass  # A failed logout must not hide the operation's result.


if __name__ == '__main__':
    raise SystemExit(main())
