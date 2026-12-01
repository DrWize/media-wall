"""Host-only maintenance worker. The application can submit IDs, never commands.

Configuration, prepared-release manifests and recovery records live outside the
application/exchange directories. Run from a stable installation, not current/.
"""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import socketserver
import stat
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import traceback
import uuid

ROOT = Path(__file__).resolve().parents[1]
IDENTIFIER = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,100}')
TRANSFER_CHUNK = 1024 * 1024


def write_json(path, value, public=False):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = path.with_name(path.name + '.' + uuid.uuid4().hex + '.tmp')
    with temporary.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, indent=2)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.chmod(0o644 if public else 0o600)
    try:
        # Windows bind-mount readers may briefly deny replacement while polling.
        for attempt in range(40):
            try:
                os.replace(temporary, path)
                break
            except PermissionError:
                if attempt == 39:
                    raise
                time.sleep(0.05)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def tree_hash(path):
    """Include file contents and symlink destinations, exclude volatile bytecode."""
    output = {}
    for child in sorted(path.rglob('*')):
        if '__pycache__' in child.parts or child.suffix == '.pyc':
            continue
        relative = child.relative_to(path).as_posix()
        if child.is_symlink():
            output[relative] = 'link:' + os.readlink(child)
        elif child.is_file():
            output[relative] = digest(child)
    return output


def load_github():
    spec = importlib.util.spec_from_file_location('maintenance_github', ROOT / 'scripts/github-releases.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_lifecycle():
    spec = importlib.util.spec_from_file_location('maintenance_lifecycle', ROOT / 'scripts/docker-lifecycle.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Worker:
    def __init__(self, config):
        self.config = config
        self.state = Path(config['state']).resolve()
        self.exchange = Path(config['exchange']).resolve()
        if self.state == self.exchange or self.state.is_relative_to(self.exchange):
            raise ValueError('Private state must be outside the application exchange')
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.releases = self.state / 'releases'
        self.releases.mkdir(exist_ok=True, mode=0o700)
        self.backups = self.state / 'backups'
        self.backups.mkdir(exist_ok=True, mode=0o700)
        self.operation = read_json(self.state / 'operation.json') if (self.state / 'operation.json').exists() else None
        self.installed = 'Unavailable'
        self.mutex = threading.RLock()
        self.lc = load_lifecycle() if config['backend'] == 'docker' else None
        self.catalog = []
        self.backup_catalog = []
        self.check_path = self.state / 'github-check.json'
        self.check_status = (read_json(self.check_path) if self.check_path.exists()
                             else {'interval': 'weekly', 'last': None, 'next': None, 'result': ''})
        self.github = config.get('github')
        if self.check_status.pop('checking', False):
            self.check_status['result'] = 'The previous GitHub check was interrupted.'

    def compose_path(self):
        active = self.lifecycle_state() / 'active.json'
        return active if active.exists() else Path(self.config['compose'])

    def lifecycle_state(self):
        return Path(self.config['lifecycle_root']) / self.config['project']

    def identity(self):
        if self.lc:
            identifier = self.lc.compose(self.config['project'], self.compose_path(), 'ps', '-a', '-q', 'preview')
            data = json.loads(self.lc.docker('inspect', identifier))[0]
            return data['Image']
        return Path('/opt/media-wall/current').resolve(strict=True).name

    def register(self, identifier, source):
        if not IDENTIFIER.fullmatch(identifier):
            raise ValueError('Invalid release ID')
        path = self.releases / (identifier + '.json')
        if path.exists():
            raise ValueError('Release ID already registered; use a new immutable ID')
        if self.lc:
            image, version = self.lc.image_info(source)
            self.lc.docker('run', '--rm', '--network', 'none', '--read-only', '--entrypoint', 'python', image,
                '-c', 'from service.maintenance import PROTOCOL_VERSION; assert PROTOCOL_VERSION == 1')
            record = {'id': identifier, 'image': image, 'version': version}
        else:
            source = Path(source).resolve(strict=True)
            if source != Path('/opt/media-wall/releases') / identifier or not (source / '.venv/bin/python').exists():
                raise ValueError('Register an installed, tested native release with its exact directory ID')
            if not (source / 'service/maintenance.py').is_file():
                raise ValueError('Prepared release must support the maintenance GUI')
            protocol = None
            for node in ast.parse((source / 'service/maintenance.py').read_text(encoding='utf-8')).body:
                if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == 'PROTOCOL_VERSION' for target in node.targets):
                    protocol = ast.literal_eval(node.value)
            if protocol != 1:
                raise ValueError('Prepared release has an incompatible maintenance protocol')
            # Only root-managed installed files may be offered for privileged activation.
            for child in [source, *source.rglob('*')]:
                info = child.stat()
                if info.st_uid != 0 or info.st_mode & 0o022:
                    raise ValueError('Native release must be root-owned and not group/world writable')
            record = {'id': identifier, 'source': str(source), 'files': tree_hash(source)}
        write_json(path, record)

    def verified_release(self, identifier):
        if not IDENTIFIER.fullmatch(identifier):
            raise ValueError('Invalid release selection')
        record = read_json(self.releases / (identifier + '.json'))
        if self.lc:
            image, version = self.lc.image_info(record['image'])
            if image != record['image'] or version != record['version']:
                raise ValueError('Prepared image verification failed')
        elif tree_hash(Path(record['source'])) != record['files']:
            raise ValueError('Prepared release checksum verification failed')
        return record

    def refresh_catalog(self):
        try:
            self.installed = self.identity()
        except (OSError, ValueError, RuntimeError, KeyError, IndexError):
            self.installed = 'Unavailable'
        releases = []
        for path in self.releases.glob('*.json'):
            try:
                record = self.verified_release(path.stem)
                if record.get('image', record['id']) != self.installed:
                    releases.append({'id': record['id'], 'label': record['id']})
            except (OSError, ValueError, RuntimeError, KeyError):
                continue
        self.catalog = sorted(releases, key=lambda item: item['id'], reverse=True)
        backups = []
        for path in self.backups.glob('*.json'):
            record = read_json(path)
            if not Path(record['path']).exists():
                continue
            label = self.release_label(record['release'])
            backups.append({'id': path.stem, 'label': record['created'] + ' · ' + label, 'created':record['created'], 'release':label})
        self.backup_catalog = sorted(backups, key=lambda item: item['created'], reverse=True)

    def viewer_record(self):
        try:
            record = read_json(self.exchange / 'windows-viewer.json')
            version = record['version']
            if re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version) and (
                    self.exchange / 'windows-viewer' / version / 'MediaWallDisplay-Setup.exe').is_file():
                return record
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return None

    def prepare_viewer(self, version, source, expected):
        if not re.fullmatch(r'(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)', version):
            raise ValueError('Invalid Windows viewer version')
        root = self.exchange / 'windows-viewer'
        root.mkdir(exist_ok=True, mode=0o755)
        root.chmod(0o755)
        destination = root / version
        installer = destination / 'MediaWallDisplay-Setup.exe'
        if not source.is_file() or source.stat().st_size > 128 * 1024 * 1024:
            raise ValueError('Invalid Windows viewer installer size')
        if not re.fullmatch('[a-f0-9]{64}', expected):
            raise ValueError('Invalid Windows viewer checksum')
        current = self.viewer_record()
        destination.mkdir(exist_ok=True, mode=0o755)
        destination.chmod(0o755)
        temporary = destination / (uuid.uuid4().hex + '.tmp')
        try:
            shutil.copyfile(source, temporary)
            with temporary.open('rb') as stream:
                if stream.read(2) != b'MZ' or digest(temporary) != expected:
                    raise ValueError('Windows viewer installer failed checksum or executable validation')
            if installer.exists():
                if digest(installer) != expected:
                    raise ValueError('Windows viewer release version already exists with different bytes')
            else:
                temporary.chmod(0o644)
                os.replace(temporary, installer)
            record = {'version': version, 'sha256': expected}
            write_json(destination / 'verified.json', record, public=True)
            if not current or tuple(map(int, current['version'].split('.'))) <= tuple(map(int, version.split('.'))):
                write_json(self.exchange / 'windows-viewer.json', record, public=True)
        finally:
            temporary.unlink(missing_ok=True)

    def release_label(self, identity):
        for path in self.releases.glob('*.json'):
            record = read_json(path)
            if record.get('image', record['id']) == identity:
                return record['id']
        return 'Build ' + identity[7:19] if identity.startswith('sha256:') else identity

    def publish(self):
        with self.mutex:
            value = {
                'available': True, 'heartbeat': time.time(), 'installed': self.release_label(self.installed),
                'releases': self.catalog, 'backups': self.backup_catalog,
                'received': [p.name.removeprefix('receipt-') for p in self.state.glob('receipt-*')],
                'operation': self.operation, 'github_token_write': bool(self.github), 'github_updates': ({**self.check_status} if self.github else None),
                'backup_transfer': not self.lc and (self.exchange / 'backup.sock').is_socket(),
            }
            try:
                write_json(self.exchange / 'status.json', value, public=True)
            except OSError:
                # Stale heartbeats disable GUI actions. A shared-folder reader
                # must not turn successful recovery into a failed transaction.
                print('Maintenance status publication unavailable; retrying on next heartbeat.', flush=True)

    def save_operation(self):
        with self.mutex:
            write_json(self.state / 'operation.json', self.operation)
            self.publish()

    def stage(self, text):
        with self.mutex:
            if not self.operation['stages'] or self.operation['stages'][-1] != text:
                self.operation['stages'].append(text)
            self.save_operation()

    def backup_record(self, identifier):
        if not IDENTIFIER.fullmatch(identifier):
            raise ValueError('Invalid backup selection')
        record = read_json(self.backups / (identifier + '.json'))
        if any(digest(Path(path)) != value for path, value in record['hashes'].items()):
            raise ValueError('Backup checksum mismatch; no data was changed')
        if self.lc:
            saved = read_json(Path(record['path']) / 'transaction.json')
            self.lc.image_info(saved['old_image'])
        else:
            result = subprocess.run([sys.executable, str(ROOT / 'deploy/native/validate-backup.py'), record['path']], capture_output=True)
            if result.returncode:
                raise ValueError('Backup validation failed; no data was changed')
        return record

    def inventory_backups(self):
        if self.lc:
            base = self.lifecycle_state()
            for transaction in base.glob('*/transaction.json'):
                record = read_json(transaction)
                data = transaction.parent / 'data.tar.gz'
                before = transaction.parent / 'before.json'
                if not record.get('data_sha256') or not data.exists() or not before.exists():
                    continue
                configuration = read_json(before)['services']['preview']
                if not any(v.get('target') == '/maintenance' and Path(v['source']).resolve() == self.exchange for v in configuration.get('volumes', [])):
                    continue  # Legacy snapshots cannot reconnect this maintenance installation.
                destination = self.backups / (transaction.parent.name + '.json')
                if not destination.exists():
                    write_json(destination, {'path': str(transaction.parent), 'release': record['old_image'],
                        'created': datetime.strptime(transaction.parent.name.split('-')[0], '%Y%m%dT%H%M%SZ').replace(tzinfo=timezone.utc).isoformat(),
                        'hashes': {str(p): digest(p) for p in (transaction, data, before)}})
        else:
            for archive in self.backups.glob('*.tar.gz'):
                destination = archive.with_name(archive.name.removesuffix('.tar.gz') + '.json')
                checksum = Path(str(archive) + '.sha256')
                metadata = Path(str(archive) + '.pending')
                if not destination.exists() and checksum.exists() and metadata.exists():
                    # Only inventory completed archives and their original release identity.
                    expected = checksum.read_text().split()[0]
                    if digest(archive) == expected:
                        write_json(destination, {**read_json(metadata), 'path': str(archive),
                            'hashes': {str(p): digest(p) for p in (archive, checksum)}})
            for path in self.backups.glob('*.json'):
                record = read_json(path)
                archive = self.backups / (path.stem + '.tar.gz')
                if ('size' not in record and archive.is_file() and str(archive) == record['path']
                        and digest(archive) == record['hashes'].get(str(archive))):
                    record.update(size=archive.stat().st_size)
                    record.setdefault('source', socket.gethostname())
                    write_json(path, record)

    def save_github_token(self, token):
        if not self.github:
            raise ValueError('GitHub release checks are not configured on this host.')
        if not isinstance(token, str) or not re.fullmatch(r'github_pat_[A-Za-z0-9_]{20,490}', token):
            raise ValueError('Enter a fine-grained GitHub personal access token.')
        repository = self.github['repository']
        if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
            raise ValueError('The host GitHub repository configuration is invalid.')
        endpoint = f'https://api.github.com/repos/{repository}/releases/latest'
        try:
            load_github().get(endpoint, token, 'application/vnd.github+json', 1024 * 1024)
        except (OSError, ValueError):
            raise ValueError('GitHub did not accept the token for the configured release repository.') from None

        path = Path(self.github['token_file'])
        with tempfile.NamedTemporaryFile(mode='w', encoding='ascii', dir=path.parent, delete=False) as stream:
            temporary = Path(stream.name)
            try:
                stream.write(token + '\n')
                stream.close()
                temporary.replace(path)
            finally:
                temporary.unlink(missing_ok=True)

    def transfer(self, stream, output_stream, send):
        request = json.loads(stream.readline(4096))
        action = request.get('action')
        if action == 'github-token':
            self.save_github_token(request.get('token'))
            send({'ok': True})
            return
        if action == 'download':
            identifier = request['id']
            if not IDENTIFIER.fullmatch(identifier):
                raise ValueError('Invalid backup selection.')
            record = read_json(self.backups / (identifier + '.json'))
            archive = self.backups / (identifier + '.tar.gz')
            with archive.open('rb') as source:
                size = os.fstat(source.fileno()).st_size
                if size != record.get('size') or hashlib.file_digest(source, 'sha256').hexdigest() != record['hashes'].get(str(archive)):
                    raise ValueError('Backup contents do not match their verification record.')
                source.seek(0)
                source_name = record['source'][:64]
                stamp = datetime.fromisoformat(record['created']).strftime('%Y%m%dT%H%M%SZ')
                filename = re.sub(r'[^A-Za-z0-9._-]', '-', f"{source_name}-{record['release']}-{stamp}")
                send({'size': size, 'filename': filename + '.tar.gz'})
                shutil.copyfileobj(source, output_stream, TRANSFER_CHUNK)
            return
        if action != 'upload':
            raise ValueError('Invalid backup transfer.')
        size = request.get('size')
        if type(size) is not int or size <= 0:
            raise ValueError('Invalid backup size.')
        candidates = []
        for path in self.backups.glob('*.json'):
            record = read_json(path)
            archive = self.backups / (path.stem + '.tar.gz')
            if record.get('size') == size and record['path'] == str(archive):
                candidates.append((path.stem, archive, record))
        if not candidates:
            raise ValueError('No backup from this installation matches that file size.')
        if shutil.disk_usage(self.backups).free < size + 256 * TRANSFER_CHUNK:
            raise ValueError('Insufficient storage for the uploaded backup.')
        send({'ready': True})
        temporary = self.backups / (uuid.uuid4().hex + '.upload')
        checksum = hashlib.sha256()
        try:
            with temporary.open('xb') as output:
                remaining = size
                while remaining:
                    block = stream.read(min(remaining, TRANSFER_CHUNK))
                    if not block:
                        raise ValueError('The upload was incomplete.')
                    output.write(block)
                    checksum.update(block)
                    remaining -= len(block)
                output.flush()
                os.fsync(output.fileno())
            match = next(((identifier, archive, record) for identifier, archive, record in candidates
                          if record['hashes'].get(str(archive)) == checksum.hexdigest()), None)
            if not match:
                raise ValueError('This file does not match a backup from this installation.')
            identifier, archive, record = match
            subprocess.run([sys.executable, str(ROOT / 'deploy/native/validate-backup.py'), str(temporary)],
                           check=True, capture_output=True, timeout=120)
            checksum_file = Path(str(archive) + '.sha256')
            # Recreate the sidecar as well when both original files were removed.
            value = f'{checksum.hexdigest()}  {archive.name}\n'.encode()
            if record['hashes'].get(str(checksum_file)) != hashlib.sha256(value).hexdigest():
                raise ValueError('The stored checksum record is incompatible.')
            if not archive.exists() or digest(archive) != checksum.hexdigest():
                os.replace(temporary, archive)
            staged_checksum = temporary.with_suffix('.upload.sha256')
            try:
                staged_checksum.write_bytes(value)
                os.replace(staged_checksum, checksum_file)
            finally:
                staged_checksum.unlink(missing_ok=True)
            self.refresh_catalog()
            self.publish()
            send({'id': identifier, **{key: record[key] for key in ('source', 'release', 'created', 'size')}})
        finally:
            temporary.unlink(missing_ok=True)

    def start_transfers(self, lock):
        worker = self

        class TransferHandler(socketserver.StreamRequestHandler):
            timeout = 60

            def handle(self):
                def send(message):
                    self.wfile.write(json.dumps(message).encode() + b'\n')

                try:
                    with lock:
                        if worker.operation and worker.operation['state'] in ('running', 'interrupted'):
                            send({'error': 'Maintenance is active or requires host recovery.'})
                            return
                        worker.transfer(self.rfile, self.wfile, send)
                except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
                    try:
                        send({'error': str(error) if type(error) is ValueError else 'Backup transfer failed validation or could not finish.'})
                    except OSError:
                        pass

        socket_path = self.exchange / 'backup.sock'
        socket_path.unlink(missing_ok=True)
        for pattern in ('*.upload', '*.upload.sha256'):
            for partial in self.backups.glob(pattern):
                partial.unlink()
        server = socketserver.UnixStreamServer(str(socket_path), TransferHandler)
        os.chown(socket_path, 0, (self.exchange / 'requests').stat().st_gid)
        socket_path.chmod(0o660)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        return server

    def command(self, action, target, identifier):
        if self.lc:
            command = [sys.executable, str(ROOT / 'scripts/docker-lifecycle.py'), '--project', self.config['project'], '--state-root', self.config['lifecycle_root']]
            if action == 'restore':
                backup = self.backup_record(target)
                return command + ['rollback', '--transaction', backup['path']]
            args = ['backup' if action == 'backup' else 'upgrade', '--compose', str(self.compose_path()), '--url', self.config['url']]
            if action == 'update':
                args += ['--image', self.verified_release(target)['image']]
            return command + args
        safety = self.backups / (identifier + '.tar.gz')
        write_json(Path(str(safety) + '.pending'), {'release': self.identity(),
                   'created': datetime.now(timezone.utc).isoformat(), 'source': socket.gethostname()})
        native = ROOT / 'deploy/native'
        if action == 'restore':
            backup = self.backup_record(target)
            return ['bash', str(native / 'rollback.sh'), backup['path'], str(safety), self.config['url']]
        if action == 'update':
            release = self.verified_release(target)
            return ['bash', str(native / 'upgrade.sh'), release['id'], str(safety), self.config['url']]
        return ['bash', str(native / 'backup.sh'), str(safety)]

    def check_space(self, action='backup', target=''):
        # Require room for a full uncompressed snapshot plus headroom before any stop.
        if self.lc:
            config = json.loads(self.lc.docker('compose', '-p', self.config['project'], '-f', self.compose_path(), 'config', '--format', 'json'))
            roots = [Path(v['source']) for v in config['services']['preview']['volumes'] if v['target'] == '/data']
        else:
            roots = [Path('/opt/media-wall'), Path('/etc/media-wall'), Path('/var/lib/media-wall')]
        size = sum(p.stat().st_size for root in roots for p in root.rglob('*') if p.is_file() and not p.is_symlink())
        restored_size = 0
        if action == 'restore':
            record = self.backup_record(target)
            archive = Path(record['path']) / 'data.tar.gz' if self.lc else Path(record['path'])
            with tarfile.open(archive) as saved:
                restored_size = sum(member.size for member in saved if member.isfile())
        headroom = 256 * 1024 * 1024
        if action == 'backup' and not self.lc:
            # Native backup streams tar directly to the archive. No restore
            # tree is created during this operation.
            if shutil.disk_usage(self.state / 'backups').free < size + headroom:
                raise ValueError('Insufficient free space on the backup destination')
            return
        required = size + max(size, restored_size) + headroom
        destinations = [self.state, *roots]
        if self.lc:
            destinations.append(self.lifecycle_state().parent)
        if any(shutil.disk_usage(path).free < required for path in destinations if path.exists()):
            raise ValueError('Insufficient free space for a complete backup and recovery')

    def execute(self, request):
        action, target, identifier = request['action'], request['target'], request['request_id']
        self.operation = {'id': identifier, 'action': action, 'state': 'running', 'stages': [], 'message': ''}
        self.save_operation()
        recovery = ''
        outcome = {'state':'interrupted', 'message':'Host maintenance ended unexpectedly. Inspect recovery records.'}
        try:
            self.stage('Validating selection and available storage')
            self.check_space(action, target)
            before = self.identity()
            command = self.command(action, target, identifier)
            self.stage('Running host maintenance')
            # Output is kept private; only fixed stage markers reach the browser.
            with (self.state / (identifier + '.log')).open('x', encoding='utf-8') as log:
                process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                    env={**os.environ, 'PYTHONUNBUFFERED': '1', 'PYTHONDONTWRITEBYTECODE': '1'})
                self.operation['pid'] = process.pid
                self.save_operation()
                for line in process.stdout:
                    log.write(line); log.flush()
                    if line.strip() in ('RECOVERY: healthy', 'RECOVERY: failed'):
                        recovery = line.strip().split(': ')[1]
                    if line.strip() in ('STAGE: Creating complete backup', 'STAGE: Creating safety backup',
                                        'STAGE: Activating prepared update', 'STAGE: Restoring selected backup',
                                        'STAGE: Checking application health', 'STAGE: Recovering previous installation'):
                        self.stage(line.strip()[7:])
                code = process.wait()
            if code:
                outcome['state'] = 'interrupted' if recovery != 'healthy' else 'failed'
                outcome['message'] = ('Operation failed. The previous installation and matching data were recovered and checked.'
                    if recovery == 'healthy' else 'Operation failed. Host inspection is required before further maintenance. Preserve all recovery backups.')
            else:
                self.stage('Verifying installed identity')
                after = self.identity()
                if action == 'update':
                    release = self.verified_release(target)
                    expected = release.get('image', release['id'])
                elif action == 'restore':
                    record = self.backup_record(target)
                    expected = record['release']
                else:
                    expected = before
                if after != expected:
                    raise RuntimeError('Installed identity does not match the completed operation; inspect the host')
                outcome['state'] = 'succeeded'
                outcome['message'] = {'update':'Update installed and health checks passed.', 'backup':'Complete backup created.', 'restore':'Backup restored and health checks passed. A safety backup was retained.'}[action]
        except (OSError, ValueError, RuntimeError, KeyError) as error:
            with (self.state / (identifier + '.log')).open('a', encoding='utf-8') as log:
                log.write(traceback.format_exc())
            outcome['state'] = 'interrupted' if self.operation.get('pid') else 'failed'
            outcome['message'] = (str(error) if isinstance(error, (ValueError, RuntimeError)) else 'Host maintenance could not complete. Inspect the private worker log.')
        finally:
            try:
                self.inventory_backups()
                self.refresh_catalog()
            except (OSError, ValueError, RuntimeError, KeyError):
                outcome = {'state':'interrupted', 'message':'Recovery inventory could not be verified. Inspect the host before further maintenance.'}
            self.operation.update(outcome)
            self.save_operation()

    def update_check(self, target):
        if not self.github:
            raise ValueError('GitHub release checks are not configured')
        now = time.time()
        if target in ('daily', 'weekly'):
            days = 1 if target == 'daily' else 7
            self.check_status.update(interval=target, next=now + days * 86400)
        else:
            scheduled = target == 'scheduled'
            if scheduled:
                days = 1 if self.check_status['interval'] == 'daily' else 7
                self.check_status['next'] = now + days * 86400
            self.check_status.update(last=now, result='Checking GitHub releases…', checking=True)
            write_json(self.check_path, self.check_status)
            def run_check(operation, label):
                try:
                    return operation(self, self.github)
                except Exception as error:
                    print(f'{label} release check failed ({type(error).__name__}).', flush=True)
                    return f'{label} release check failed. Check host release configuration and artifacts.'
            module = load_github()
            result = run_check(module.stage, 'Server')
            viewer_result = run_check(module.stage_viewer, 'Windows viewer')
            self.check_status.update(result=result, viewer_result=viewer_result, checking=False)
        write_json(self.check_path, self.check_status)

    def consume(self):
        request_path = self.exchange / 'requests/request.json'
        if not request_path.exists():
            return
        descriptor = os.open(request_path, os.O_RDONLY | getattr(os, 'O_NOFOLLOW', 0))
        try:
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode) or info.st_size > 2048:
                raise ValueError('Invalid maintenance request file')
            with os.fdopen(descriptor, 'r', encoding='utf-8', closefd=False) as stream:
                request = json.load(stream)
            if (set(request) != {'action', 'target', 'request_id'} or request['action'] not in ('update', 'backup', 'restore', 'github-check', 'github-schedule')
                    or not isinstance(request['request_id'], str) or not re.fullmatch('[a-f0-9]{32}', request['request_id'])
                    or not isinstance(request['target'], str)
                    or (request['action'] == 'backup' and request['target'] != '')
                    or (request['action'] != 'backup' and not IDENTIFIER.fullmatch(request['target']))):
                raise ValueError('Invalid maintenance request')
            receipt = self.state / ('receipt-' + request['request_id'])
            if receipt.exists():
                return
            if self.operation and self.operation['state'] in ('running', 'interrupted'):
                return
            if request['action'] in ('github-check', 'github-schedule'):
                options = ('now',) if request['action'] == 'github-check' else ('daily', 'weekly')
                if request['target'] not in options:
                    raise ValueError('Invalid GitHub check request')
                receipt.touch(mode=0o600, exist_ok=False)
                self.update_check(request['target'])
                return
            self.operation = {'id':request['request_id'], 'action':request['action'], 'state':'running',
                              'stages':[], 'message':'Request accepted by host'}
            self.save_operation()
            receipt.touch(mode=0o600, exist_ok=False)
            self.execute(request)
        finally:
            os.close(descriptor)
            request_path.unlink(missing_ok=True)

    def run(self):
        # OS lock is released on crash; persisted running state remains blocked.
        with (self.state / 'worker.lock').open('a+b') as lock:
            if os.name == 'nt':
                import msvcrt
                lock.seek(0); lock.write(b'0'); lock.flush(); lock.seek(0)
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            if self.operation and self.operation['state'] == 'running':
                self.operation.update(state='interrupted', message='Maintenance was interrupted. Inspect the host and reconcile before another operation.')
                self.save_operation()
            self.inventory_backups()
            self.refresh_catalog()
            operation_lock = threading.Lock()
            if not self.lc and hasattr(socketserver, 'UnixStreamServer') and sys.platform.startswith('linux'):
                self.start_transfers(operation_lock)
            def heartbeat():
                while True:
                    self.publish()
                    time.sleep(3)
            threading.Thread(target=heartbeat, daemon=True).start()
            catalog_stamp = 0
            while True:
                try:
                    if operation_lock.acquire(blocking=False):
                        try:
                            self.consume()
                            blocked = self.operation and self.operation['state'] in ('running', 'interrupted')
                            if self.github and not blocked and time.time() >= (self.check_status['next'] or 0):
                                self.update_check('scheduled')
                        finally:
                            operation_lock.release()
                    if time.monotonic() - catalog_stamp > 30:
                        self.refresh_catalog()
                        catalog_stamp = time.monotonic()
                except (OSError, ValueError, KeyError, TypeError):
                    print('Rejected invalid maintenance request; inspect host exchange permissions.', flush=True)
                time.sleep(1)

    def reconcile(self, expected):
        if not self.operation or self.operation['state'] != 'interrupted':
            raise ValueError('Only an interrupted operation needs reconciliation')
        pid = self.operation.get('pid')
        if pid:
            if os.name == 'nt':
                running = '"' + str(pid) + '"' in subprocess.check_output(['tasklist', '/FI', f'PID eq {pid}', '/FO', 'CSV', '/NH'], text=True)
            else:
                try:
                    os.kill(pid, 0)
                    running = True
                except ProcessLookupError:
                    running = False
            if running:
                raise ValueError('The recorded helper process still exists; inspect it before reconciliation')
        if self.identity() != expected:
            raise ValueError('Installed identity differs from the inspected identity')
        if self.lc:
            state = self.lifecycle_state()
            if (state / 'operation.lock').exists():
                raise ValueError('Lifecycle lock remains; inspect the host before removing a stale lock')
            _, version = self.lc.image_info(expected)
            self.lc.health.check(self.config['url'], version)
        else:
            result = subprocess.run(['flock', '-n', '/run/lock/media-wall-lifecycle.lock', sys.executable,
                str(ROOT / 'scripts/check-health.py'), '--url', self.config['url'],
                '--version-file', '/opt/media-wall/current/service/version.py'], capture_output=True)
            if result.returncode:
                raise ValueError('Lifecycle lock or application health verification failed')
        self.inventory_backups()
        self.operation.update(state='failed', message='Interrupted operation inspected on the host. Installed identity and application health verified; maintenance is available again.')
        self.operation.pop('pid', None)
        self.save_operation()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', required=True, type=Path)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('run')
    prepare = commands.add_parser('prepare')
    prepare.add_argument('--id', required=True)
    prepare.add_argument('--source', required=True)
    prepare_viewer = commands.add_parser('prepare-viewer')
    prepare_viewer.add_argument('--version', required=True)
    prepare_viewer.add_argument('--source', required=True, type=Path)
    prepare_viewer.add_argument('--checksum', required=True, type=Path)
    reconcile = commands.add_parser('reconcile')
    reconcile.add_argument('--expected-installed', required=True)
    reconcile.add_argument('--acknowledge-inspection', action='store_true', required=True)
    worker_args = parser.parse_args()
    config = read_json(worker_args.config)
    if config['backend'] not in ('native', 'docker'):
        parser.error('Unknown backend')
    os.umask(0o077)
    worker = Worker(config)
    if worker_args.command == 'prepare':
        worker.register(worker_args.id, worker_args.source)
        print('Prepared release registered. The worker refreshes its catalog within 30 seconds.')
    elif worker_args.command == 'prepare-viewer':
        github = load_github()
        expected = github.read_checksum(worker_args.checksum.read_bytes(), github.INSTALLER)
        worker.prepare_viewer(worker_args.version, worker_args.source, expected)
        print('Verified Windows viewer installer is ready to download.')
    elif worker_args.command == 'reconcile':
        # Require the worker to be stopped during host reconciliation.
        with (worker.state / 'worker.lock').open('a+b') as lock:
            if os.name == 'nt':
                import msvcrt
                lock.seek(0); msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            worker.reconcile(worker_args.expected_installed)
    else:
        worker.run()


if __name__ == '__main__':
    main()
