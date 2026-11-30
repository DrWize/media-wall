"""Unprivileged file bridge to the separately installed host maintenance worker."""
import json
import os
from pathlib import Path
import re
import socket
import time
import uuid

PROTOCOL_VERSION = 1
TRANSFER_CHUNK = 1024 * 1024


def transfer_socket():
    root = exchange_root()
    if not root or not (root / 'backup.sock').is_socket():
        raise ValueError('Backup transfer is unavailable on this host.')
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    connection.settimeout(120)
    try:
        connection.connect(str(root / 'backup.sock'))
    except OSError:
        connection.close()
        raise
    return connection


def transfer_reply(stream):
    response = json.loads(stream.readline(4096))
    if 'error' in response:
        raise ValueError(response['error'])
    return response


def exchange_root():
    value = os.environ.get('MEDIA_WALL_MAINTENANCE_DIR')
    return Path(value) if value else None


VIEWER_VERSION = re.compile(r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)')
VIEWER_EXE = 'MediaWallDisplay-Setup.exe'


def viewer_installers():
    root = exchange_root()
    if not root:
        return {}
    catalog = {}
    for directory in (root / 'windows-viewer').glob('*'):
        version = directory.name
        if not VIEWER_VERSION.fullmatch(version):
            continue
        installer = directory / VIEWER_EXE
        try:
            record = json.loads((directory / 'verified.json').read_text(encoding='utf-8'))
            if (record['version'] == version and re.fullmatch('[a-f0-9]{64}', record['sha256'])
                    and installer.is_file()):
                catalog[version] = installer
        except (OSError, ValueError, KeyError, TypeError):
            continue
    # Current installer metadata from older workers is still trusted.
    try:
        version = json.loads((root / 'windows-viewer.json').read_text(encoding='utf-8'))['version']
        if VIEWER_VERSION.fullmatch(version):
            installer = root / 'windows-viewer' / version / VIEWER_EXE
            if installer.is_file():
                catalog[version] = installer
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return dict(sorted(catalog.items(), key=lambda item: tuple(map(int, item[0].split('.'))), reverse=True))


def viewer_installer(version=None):
    catalog = viewer_installers()
    if version is not None:
        return catalog.get(version), version if version in catalog else None
    if catalog:
        latest = next(iter(catalog))
        return catalog[latest], latest
    bundled = Path(__file__).with_name('downloads') / VIEWER_EXE
    return (bundled, None) if bundled.is_file() else (None, None)


def status():
    root = exchange_root()
    unavailable = {'available': False, 'message': 'Maintenance is not connected. Install the host maintenance worker.',
                   'releases': [], 'backups': [], 'operation': None}
    if not root:
        return unavailable
    try:
        value = json.loads((root / 'status.json').read_text(encoding='utf-8'))
        if time.time() - value['heartbeat'] > 20:
            return {**value, 'available': False, 'message': 'Maintenance worker is offline. Actions are disabled.'}
        return value
    except (OSError, ValueError, KeyError, TypeError):
        return unavailable


def submit(data):
    if set(data) != {'action', 'target', 'request_id'}:
        raise ValueError('Invalid maintenance request')
    action, target, request_id = data['action'], data['target'], data['request_id']
    if (action not in ('update', 'backup', 'restore', 'github-check', 'github-schedule') or not isinstance(target, str)
            or not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,100}|', target)
            or not isinstance(request_id, str) or not re.fullmatch(r'[a-f0-9]{32}', request_id)
            or (action == 'backup') != (target == '')):
        raise ValueError('Invalid maintenance action or selection')
    current = status()
    if not current['available']:
        raise ValueError(current['message'])
    operation = current.get('operation') or {}
    if operation.get('id') == request_id:
        return {'id': request_id}
    if operation.get('state') in ('running', 'interrupted'):
        raise ValueError('Another operation is active or requires host recovery')
    choices = current.get('releases' if action == 'update' else 'backups', [])
    if action in ('github-check', 'github-schedule'):
        options = ('now',) if action == 'github-check' else ('daily', 'weekly')
        if not current.get('github_updates') or target not in options:
            raise ValueError('GitHub release checks are unavailable or invalid')
    elif action != 'backup' and target not in {item['id'] for item in choices}:
        raise ValueError('Selected release or backup is no longer available')
    root = exchange_root() / 'requests'
    temporary = root / (uuid.uuid4().hex + '.tmp')
    try:
        with temporary.open('x', encoding='utf-8') as stream:
            json.dump(data, stream)
        try:
            os.link(temporary, root / 'request.json')
        except FileExistsError:
            existing = json.loads((root / 'request.json').read_text(encoding='utf-8'))
            if existing != data:
                raise ValueError('Another maintenance request is already queued') from None
    finally:
        temporary.unlink(missing_ok=True)
    return {'id': request_id}
