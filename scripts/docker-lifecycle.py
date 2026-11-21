"""Upgrade an existing Compose installation or restore its matching image/data backup.

All deployment records stay under .local; they may contain private Compose values.
Images must be built/pulled and reviewed before calling this tool.
"""
import argparse
import copy
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import uuid
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('check_health', ROOT / 'scripts/check-health.py')
health = importlib.util.module_from_spec(spec)
spec.loader.exec_module(health)


def docker(*args):
    result = subprocess.run(['docker', *map(str, args)], capture_output=True, text=True)
    if result.returncode:
        # Do not echo resolved configuration or secrets from Docker's error output.
        raise RuntimeError('Docker command failed: ' + ' '.join(map(str, args[:2])))
    return result.stdout.strip()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
    path.chmod(0o600)


def compose(project, config, *args):
    return docker('compose', '-p', project, '-f', config, *args)


def bind_path(value):
    value = value.replace('\\', '/').rstrip('/')
    if re.match(r'^[A-Za-z]:/', value):
        return '/run/desktop/mnt/host/' + value[0].lower() + value[2:].lower()
    return value


def image_info(image):
    info = json.loads(docker('image', 'inspect', image))[0]
    version = docker('run', '--rm', '--network', 'none', '--read-only', '--entrypoint', 'python',
                     info['Id'], '-c', 'from service.version import VERSION; print(VERSION)')
    if not re.fullmatch(r'[A-Za-z0-9._+-]+', version):
        raise ValueError('Invalid image service version')
    return info['Id'], version


# Execute against the fixed /data mount in a disposable helper. Retain Linux metadata
# in tar even when the backup lives on Windows. No Docker socket in the helper.
BACKUP = """
import os, pathlib, tarfile
os.umask(0o077)
if any(p.is_symlink() or not (p.is_file() or p.is_dir()) for p in pathlib.Path('/data').rglob('*')):
    raise ValueError('Data links/special files require a separately reviewed backup procedure')
with tarfile.open('/backup/data.tar.gz', 'x:gz') as archive:
    archive.add('/data', arcname='data')
os.chown('/backup/data.tar.gz', int(os.environ['BACKUP_UID']), int(os.environ['BACKUP_GID']))
"""
RESTORE = """
import pathlib, shutil, tarfile
root = pathlib.Path('/data')
with tarfile.open('/backup/data.tar.gz', 'r:gz') as archive:
    members = archive.getmembers()
    if not members or any(m.name != 'data' and not m.name.startswith('data/') or
                          '..' in m.name.split('/') or not (m.isfile() or m.isdir())
                          for m in members):
        raise ValueError('Unexpected data archive path or type')
    for child in root.iterdir():
        if child.is_dir() and not child.is_symlink(): shutil.rmtree(child)
        else: child.unlink()
    # Links/special files/traversal were rejected above. Retain numeric ownership
    # so the unprivileged application can read its restored private files.
    archive.extractall('/', members=members, filter='tar', numeric_owner=True)
"""


def data_action(record, directory, restore=False):
    docker('run', '--rm', '--network', 'none', '--read-only', '--user', '0:0',
           '--env', 'BACKUP_UID=' + str(os.getuid() if hasattr(os, 'getuid') else 0),
           '--env', 'BACKUP_GID=' + str(os.getgid() if hasattr(os, 'getgid') else 0),
           '--mount', 'type=bind,source=' + record['data'] + ',target=/data' + ('' if restore else ',readonly'),
           '--mount', 'type=bind,source=' + str(directory) + ',target=/backup' + (',readonly' if restore else ''),
           '--entrypoint', 'python', record['old_image'], '-c', RESTORE if restore else BACKUP)


def checksum(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def snapshot(record, directory):
    data_action(record, directory)
    record['data_sha256'] = checksum(directory / 'data.tar.gz')
    write_json(directory / 'transaction.json', record)


def recover(record, directory, timeout):
    if checksum(directory / 'data.tar.gz') != record['data_sha256']:
        raise ValueError('Backup checksum mismatch; no restore attempted')
    config = directory / 'before.json'
    compose(record['project'], config, 'stop', 'preview')
    data_action(record, directory, restore=True)
    compose(record['project'], config, 'up', '-d', '--no-build', '--pull', 'never', 'preview')
    print('STAGE: Checking application health', flush=True)
    health.check(record['url'], record['old_version'], timeout)
    write_json(directory.parent / 'active.json', json.loads(config.read_text(encoding='utf-8')))
    if not record['was_running']:
        compose(record['project'], config, 'stop', 'preview')


def transaction_dir(state):
    directory = state / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex[:8])
    directory.mkdir(mode=0o700)
    return directory


def upgrade(args, state):
    command = ['compose', '-p', args.project]
    for path in args.compose:
        command += ['-f', str(Path(path).resolve())]
    config = json.loads(docker(*command, 'config', '--format', 'json'))
    if set(config['services']) != {'preview'}:
        raise ValueError('This helper supports the single-service Media Wall Compose deployment only')
    ids = docker(*command, 'ps', '-a', '-q', 'preview').splitlines()
    if len(ids) != 1:
        raise ValueError('Expected one existing preview service; use the fresh-install instructions first')
    current = json.loads(docker('inspect', ids[0]))[0]
    mounts = [m for m in current['Mounts'] if m['Destination'] == '/data' and m['Type'] == 'bind']
    extras = [m for m in current['Mounts'] if m['Destination'] != '/data']
    if len(mounts) != 1 or any(m['Destination'] != '/maintenance' or m['Type'] != 'bind' for m in extras):
        raise ValueError('Expected one persistent bind mount at /data')
    old_image, old_version = image_info(current['Image'])
    backup_only = args.action == 'backup'
    new_image, new_version = (old_image, old_version) if backup_only else image_info(args.image)
    if old_image == new_image and not backup_only:
        raise ValueError('The requested image is already installed')
    service = config['services']['preview']
    volumes = [v for v in service.get('volumes', []) if v['target'] == '/data' and v['type'] == 'bind']
    if len(volumes) != 1:
        raise ValueError('Compose must retain the existing /data bind mount')
    # Docker Desktop reports Windows bind sources through its Linux host mount.
    if bind_path(volumes[0]['source']) != bind_path(mounts[0]['Source']):
        raise ValueError('Compose data path differs from the running container')
    extra_volumes = [v for v in service.get('volumes', []) if v['target'] != '/data']
    if (len(extra_volumes) != len(extras) or any(v['target'] != '/maintenance' or v['type'] != 'bind' for v in extra_volumes)
            or extras and bind_path(extra_volumes[0]['source']) != bind_path(extras[0]['Source'])):
        raise ValueError('Compose must preserve the maintenance exchange mount')
    bindings = current['NetworkSettings']['Ports'].get('8080/tcp') or current['HostConfig']['PortBindings'].get('8080/tcp')
    url = urlsplit(args.url)
    if (not bindings or len(bindings) != 1 or bindings[0]['HostIp'] != '127.0.0.1' or
            url.scheme != 'http' or url.hostname != '127.0.0.1' or url.path not in ('', '/') or
            url.query or url.fragment or url.username or url.password or str(url.port) != bindings[0]['HostPort']):
        raise ValueError('Use the existing loopback HTTP port as --url; remote deployments need separate review')
    service['ports'] = [{'target': 8080, 'published': bindings[0]['HostPort'], 'host_ip': '127.0.0.1', 'protocol': 'tcp'}]
    service.pop('build', None)
    service['image'] = old_image
    service['command'] = current['Config']['Cmd']
    service['entrypoint'] = current['Config']['Entrypoint'] or []
    # Preserve current runtime environment as well as preview/live command.
    service['environment'] = dict(item.split('=', 1) for item in current['Config']['Env'])
    record = {'project': args.project, 'data': volumes[0]['source'], 'old_image': old_image,
              'old_version': old_version, 'new_image': new_image, 'new_version': new_version,
              'url': args.url, 'was_running': current['State']['Running']}
    if record['was_running']:
        health.check(args.url, old_version, args.timeout)
    directory = transaction_dir(state)
    write_json(directory / 'before.json', config)
    target = copy.deepcopy(config)
    target['services']['preview']['image'] = new_image
    write_json(directory / 'after.json', target)
    write_json(directory / 'transaction.json', record)
    write_json(state / 'active.json', config)
    print('Recovery record:', directory, flush=True)
    ready = False
    try:
        print('STAGE: Creating complete backup', flush=True)
        compose(args.project, directory / 'before.json', 'stop', 'preview')
        snapshot(record, directory)
        ready = True
        if backup_only:
            if record['was_running']:
                compose(args.project, directory / 'before.json', 'up', '-d', '--no-build', '--pull', 'never', 'preview')
                print('STAGE: Checking application health', flush=True)
                health.check(args.url, old_version, args.timeout)
            print('Backup healthy.', flush=True)
            return
        print('STAGE: Activating prepared update', flush=True)
        compose(args.project, directory / 'after.json', 'up', '-d', '--no-build', '--pull', 'never', 'preview')
        print('STAGE: Checking application health', flush=True)
        health.check(args.url, new_version, args.timeout)
        write_json(state / 'active.json', target)
        if not record['was_running']:
            compose(args.project, directory / 'after.json', 'stop', 'preview')
    except BaseException:
        if ready:
            print('Upgrade failed; restoring previous image and matching data.', flush=True)
            print('STAGE: Recovering previous installation', flush=True)
            try:
                recover(record, directory, args.timeout)
                print('RECOVERY: healthy', flush=True)
            except BaseException:
                compose(args.project, directory / 'before.json', 'stop', 'preview')
                print('RECOVERY: failed', flush=True)
                raise
        elif record['was_running']:
            compose(args.project, directory / 'before.json', 'up', '-d', '--no-build', '--pull', 'never', 'preview')
        raise
    print('Upgrade healthy. Rollback record:', directory)


def rollback(args, state):
    directory = Path(args.transaction).resolve()
    if directory.parent != state:
        raise ValueError('Use a transaction from this project state directory')
    record = json.loads((directory / 'transaction.json').read_text(encoding='utf-8'))
    if record['project'] != args.project or checksum(directory / 'data.tar.gz') != record['data_sha256']:
        raise ValueError('Backup project/checksum mismatch')
    active = state / 'active.json'
    if not active.exists():
        raise ValueError('Missing active deployment record; inspect before recovery')
    current = json.loads(docker('inspect', compose(args.project, active, 'ps', '-a', '-q', 'preview')))[0]
    mounts = current['Mounts']
    data_mounts = [m for m in mounts if m['Destination'] == '/data' and m['Type'] == 'bind']
    if (len(data_mounts) != 1 or any(m['Destination'] not in ('/data', '/maintenance') for m in mounts) or
            bind_path(data_mounts[0]['Source']) != bind_path(record['data'])):
        raise ValueError('Current data mount differs from this backup; no restore attempted')
    safety = transaction_dir(state)
    before = json.loads(active.read_text(encoding='utf-8'))
    old_image, old_version = image_info(current['Image'])
    before['services']['preview']['image'] = old_image
    saved = {**record, 'old_image': old_image, 'old_version': old_version,
             'was_running': current['State']['Running']}
    write_json(safety / 'before.json', before)
    compose(args.project, active, 'stop', 'preview')
    ready = False
    try:
        print('STAGE: Creating safety backup', flush=True)
        snapshot(saved, safety)
        ready = True
        print('STAGE: Restoring selected backup', flush=True)
        recover({**record, 'was_running': saved['was_running']}, directory, args.timeout)
    except BaseException:
        if ready:
            try:
                print('STAGE: Recovering previous installation', flush=True)
                recover(saved, safety, args.timeout)
                print('RECOVERY: healthy', flush=True)
            except BaseException:
                compose(args.project, active, 'stop', 'preview')
                print('RECOVERY: failed', flush=True)
                raise
        elif saved['was_running']:
            compose(args.project, active, 'up', '-d', '--no-build', '--pull', 'never', 'preview')
        raise
    print('Rollback healthy. Pre-rollback safety backup:', safety)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', default='media-wall-platform-preview')
    parser.add_argument('--timeout', type=int, default=60)
    parser.add_argument('--state-root', type=Path, default=ROOT / '.local/lifecycle')
    commands = parser.add_subparsers(dest='action', required=True)
    update = commands.add_parser('upgrade')
    update.add_argument('--compose', action='append', required=True)
    update.add_argument('--image', required=True)
    update.add_argument('--url', default='http://127.0.0.1:8084')
    backup = commands.add_parser('backup')
    backup.add_argument('--compose', action='append', required=True)
    backup.add_argument('--url', default='http://127.0.0.1:8084')
    restore = commands.add_parser('rollback')
    restore.add_argument('--transaction', required=True)
    args = parser.parse_args()
    if not re.fullmatch(r'[a-z0-9][a-z0-9_-]*', args.project) or args.timeout < 2:
        parser.error('Use a valid Compose project name and timeout >= 2 seconds')
    state = args.state_root.resolve() / args.project
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock = state / 'operation.lock'
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError:
        parser.error('Lifecycle operation locked; check for a running operation before removing a stale lock')
    try:
        os.close(descriptor)
        (rollback if args.action == 'rollback' else upgrade)(args, state)
    finally:
        lock.unlink()


if __name__ == '__main__':
    try:
        main()
    except (RuntimeError, ValueError, OSError) as error:
        sys.exit(str(error))
