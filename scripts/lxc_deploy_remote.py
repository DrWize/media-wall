"""Native deployment job run by a transient systemd service.

The job and backups live outside the application's backup/restore trees.
"""
import argparse
import ast
import base64
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import time

from lxc_release import checksum, extract, validate, ID
import lxc_inventory

BASE = Path('/root/media-wall-deploy')
RELEASES = Path('/opt/media-wall/releases')
CURRENT = Path('/opt/media-wall/current')
BACKUPS = Path('/root/media-wall-backups')
LOCK = Path('/run/lock/media-wall-deploy.lock')
URL = 'http://127.0.0.1:8080'
WORKER_UNIT = 'media-wall-maintenance.service'
WORKER_ROOT = Path('/opt/media-wall-maintenance')
EXCHANGE = Path('/var/lib/media-wall-maintenance-exchange')
LOG_CHUNK_BYTES = 32 * 1024
LOG_REPLAY_BYTES = 8 * 1024


def save(path, data):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8')
    os.replace(temporary, path)


def read_job_log(path, offset):
    try:
        with path.open('rb') as stream:
            size = os.fstat(stream.fileno()).st_size
            if offset == -1:
                offset = max(0, size - LOG_REPLAY_BYTES)
                stream.seek(offset)
                if offset:
                    offset += len(stream.readline(LOG_REPLAY_BYTES))
                    if offset == size:
                        offset = size - LOG_REPLAY_BYTES
            offset = min(offset, size)
            stream.seek(offset)
            chunk = stream.read(min(LOG_CHUNK_BYTES, size - offset))
    except FileNotFoundError:
        chunk, size, offset = b'', 0, 0
    next_offset = offset + len(chunk)
    return {'data': base64.b64encode(chunk).decode('ascii'), 'offset': next_offset, 'more': next_offset < size}


def preflight(size):
    if os.geteuid() != 0:
        raise ValueError('Run the deployment as root')
    active = CURRENT.resolve(strict=True)
    if active.parent != RELEASES or not (active / 'service/app.py').is_file():
        raise ValueError('Expected the standard Media Wall native installation')
    for command in ('python3', 'node', 'bash', 'flock', 'tar', 'systemctl', 'systemd-run', 'unshare', 'ip'):
        if not shutil.which(command):
            raise ValueError('Missing prerequisite: ' + command)
    subprocess.run(['systemctl', 'is-active', '--quiet', 'media-wall'], check=True)
    size_on_disk = sum(p.stat().st_size for root in ('/opt/media-wall', '/etc/media-wall', '/var/lib/media-wall')
                       for p in Path(root).rglob('*') if p.is_file() and not p.is_symlink())
    required = size_on_disk + 2 * size + 1024 * 1024 * 1024
    for root in ('/root', '/opt', '/var/lib'):
        free = shutil.disk_usage(root).free
        if free < required:
            mib = 1024 ** 2
            raise ValueError(f'Insufficient free space for staging, runtime and backup on {root}: '
                             f'{free // mib} MiB available, {(required + mib - 1) // mib} MiB required.')
    return active.name


def installed_files(record):
    prefixes = ('service/', 'tests/', 'deploy/', 'scripts/', 'desktop/', 'firmware/', 'docs/',
                'integrations/', 'custom_components/')
    root_files = ('requirements-service.txt', 'requirements-native.lock', 'README.md', 'TODO.md')
    selected = {name: digest for name, digest in record['files'].items()
                if name.startswith(prefixes) or name in root_files}
    root = RELEASES / record['release_id']
    if not (root / '.venv/bin/python').exists():
        raise ValueError('Installed release has no Python runtime')
    for name, digest in selected.items():
        path = root / name
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(root) or checksum(path) != digest:
            raise ValueError('Installed source does not match the selected package: ' + name)
    return selected


def version_tuple(source):
    for node in ast.parse((source / 'service/version.py').read_text(encoding='utf-8')).body:
        if isinstance(node, ast.Assign) and any(isinstance(item, ast.Name) and item.id == 'VERSION' for item in node.targets):
            value = ast.literal_eval(node.value)
            match = re.match(r'^(\d+)\.(\d+)\.(\d+)(?:$|[-+])', value) if isinstance(value, str) else None
            return tuple(map(int, match.groups())) if match else None
    return None


def run_job(job, expected):
    import fcntl
    result = {'state': 'running', 'stage': 'Checking installation', 'job': job.name}
    activation_log_start = 0
    save(job / 'result.json', result)
    def stage(message):
        result['stage'] = message
        save(job / 'result.json', result)
    try:
        with LOCK.open('a') as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            record = validate(job / 'package.tar.gz', expected)
            release = record['release_id']
            current = preflight(record['bytes'])
            result.update(previous=current, release=release)
            receipts = BASE / 'releases'
            receipts.mkdir(parents=True, exist_ok=True, mode=0o700)
            receipt = receipts / (release + '.json')
            trusted = receipt.exists() and json.loads(receipt.read_text())['sha256'] == expected
            if current == release:
                if not trusted:
                    raise ValueError('Release ID is already active without a matching deployment receipt; inspect it before reuse')
                installed_files(record)
                check_health(CURRENT, job)
                result.update(state='succeeded', stage='Selected application release is already installed')
                connect_maintenance(job, result, release)
                return
            if any(item['release'] == release for item in lxc_inventory.inventory()['backups']):
                raise ValueError('A matching backup exists for this earlier release. Select Restore from the version menu to keep code and data together.')
            already_staged = (RELEASES / release).exists()
            if already_staged and not trusted:
                raise ValueError('Release directory already exists without a matching successful staging receipt; use a new release ID')
            stage('Extracting verified package')
            source = job / 'source'
            extract(job / 'package.tar.gz', expected, source)
            proposed, active_version = version_tuple(source), version_tuple(CURRENT)
            if proposed and active_version and proposed < active_version:
                raise ValueError('Installing an older application version over newer data is blocked. Select a matching Restore snapshot.')
            if already_staged:
                installed_files(record)
            else:
                stage('Preparing and testing the new release')
                execute(['bash', str(source / 'deploy/native/update.sh'), str(source), release, '--isolated-tests'], job)
                installed_files(record)
                save(receipt, {'sha256': expected, 'release': release, 'tested_at': time.time()})
            backups = BACKUPS
            backups.mkdir(mode=0o700, exist_ok=True)
            backup = backups / ('pre-' + release + '-' + job.name + '.tar.gz')
            result['backup'] = str(backup)
            result['activation_started'] = True
            activation_log_start = (job / 'output.log').stat().st_size if (job / 'output.log').exists() else 0
            stage('Backing up and activating the selected release')
            execute(['bash', str(source / 'deploy/native/upgrade.sh'), release, str(backup), URL], job)
            try:
                stage('Verifying active release and service health')
                if CURRENT.resolve().name != release:
                    raise ValueError('Unexpected active release after upgrade')
                installed_files(record)
                check_health(source, job)
            except Exception:
                stage('Post-activation verification failed; restoring the previous installation')
                safety = backups / ('postcheck-' + job.name + '.tar.gz')
                execute(['bash', str(source / 'deploy/native/rollback.sh'), str(backup), str(safety), URL], job)
                with (job / 'output.log').open('a') as output:
                    output.write('\nRECOVERY: healthy\n')
                raise
            result.update(state='succeeded', stage='Update complete; previous release and full backup retained')
            connect_maintenance(job, result, release)
    except Exception as error:
        log = (job / 'output.log').read_bytes()[activation_log_start:].decode('utf-8', errors='replace') if (job / 'output.log').exists() else ''
        result.update(state='failed', stage=str(error), recovered=bool(result.get('activation_started') and 'RECOVERY: healthy' in log))
    finally:
        save(job / 'result.json', result)


def execute(command, job):
    with (job / 'output.log').open('a', encoding='utf-8') as output:
        result = subprocess.run(command, stdout=output, stderr=subprocess.STDOUT,
                                env={**os.environ, 'PYTHONDONTWRITEBYTECODE': '1', 'PYTHONUNBUFFERED': '1'})
    if result.returncode:
        raise RuntimeError('Deployment step failed. Inspect ' + str(job / 'output.log'))


def check_health(source, job):
    execute(['python3', str(source / 'scripts/check-health.py'), '--url', URL,
             '--version-file', str(CURRENT / 'service/version.py')], job)
    execute(['systemctl', 'is-active', '--quiet', 'media-wall'], job)


def connect_maintenance(job, result, release):
    installer = CURRENT / 'scripts/install-maintenance.py'
    if not installer.is_file() or not (CURRENT / 'service/maintenance.py').is_file():
        result['maintenance'] = 'This release does not include web maintenance.'
        return
    try:
        save(job / 'result.json', {**result, 'state': 'running', 'stage': 'Verifying the web maintenance worker'})
        worker_installed = WORKER_ROOT.exists()
        if not worker_installed:
            execute(['python3', str(installer), '--backend', 'native', '--url', URL], job)
            execute(['systemctl', 'daemon-reload'], job)
        if subprocess.run(['systemctl', 'is-enabled', '--quiet', WORKER_UNIT]).returncode:
            execute(['systemctl', 'enable', '--now', WORKER_UNIT], job)
        elif subprocess.run(['systemctl', 'is-active', '--quiet', WORKER_UNIT]).returncode:
            execute(['systemctl', 'start', WORKER_UNIT], job)
        if not worker_installed:
            execute(['systemctl', 'restart', 'media-wall'], job)
            check_health(CURRENT, job)
        pid = int(subprocess.check_output(['systemctl', 'show', '-p', 'MainPID', '--value', 'media-wall'], text=True))
        expected = b'MEDIA_WALL_MAINTENANCE_DIR=' + os.fsencode(EXCHANGE)
        if pid <= 0 or expected not in Path(f'/proc/{pid}/environ').read_bytes().split(b'\0'):
            raise RuntimeError('Media Wall is missing the maintenance environment override')
        if subprocess.run(['runuser', '-u', 'media-wall', '--', 'test', '-w', str(EXCHANGE / 'requests')]).returncode:
            raise RuntimeError('Media Wall cannot write to the maintenance request directory')
        deadline = time.monotonic() + 45
        while time.monotonic() < deadline:
            try:
                status = json.loads(subprocess.check_output(
                    ['runuser', '-u', 'media-wall', '--', 'cat', str(EXCHANGE / 'status.json')],
                    text=True, stderr=subprocess.DEVNULL, timeout=5))
                if status['available'] and status['installed'] == release and time.time() - status['heartbeat'] <= 20:
                    result['maintenance'] = f'Web maintenance connected for {release}'
                    return
            except (ValueError, KeyError, TypeError, subprocess.SubprocessError):
                pass
            time.sleep(1)
        raise RuntimeError('The worker did not publish a fresh status for the active release')
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as error:
        result['maintenance'] = f'Web maintenance needs attention: {error}'


def restore_job(job, backup_id, expected):
    import fcntl
    result = {'state':'running', 'stage':'Validating selected recovery snapshot', 'job':job.name, 'action':'restore'}
    save(job / 'result.json', result)
    try:
        if not lxc_inventory.ID.fullmatch(backup_id):
            raise ValueError('Invalid backup ID')
        with LOCK.open('a') as lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            archive = BACKUPS / (backup_id + '.tar.gz')
            record = lxc_inventory.backup_info(archive)
            if record['sha256'] != expected or checksum(archive) != expected:
                raise ValueError('Selected backup changed or failed checksum verification')
            current = preflight(archive.stat().st_size)
            tools = job / 'tools'
            execute(['python3', str(tools / 'deploy/native/validate-backup.py'), str(archive)], job)
            safety = BACKUPS / ('before-restore-' + job.name + '.tar.gz')
            result.update(previous=current, release=record['release'], backup=str(safety), activation_started=True,
                          stage='Creating a safety backup and restoring the selected release with its matching data')
            save(job / 'result.json', result)
            execute(['bash', str(tools / 'deploy/native/rollback.sh'), str(archive), str(safety), URL], job)
            try:
                if CURRENT.resolve().name != record['release']:
                    raise ValueError('Restored release identity did not match the selected backup')
                check_health(tools, job)
            except Exception:
                emergency = BACKUPS / ('failed-restore-' + job.name + '.tar.gz')
                execute(['bash', str(tools / 'deploy/native/rollback.sh'), str(safety), str(emergency), URL], job)
                with (job / 'output.log').open('a') as output:
                    output.write('\nRECOVERY: healthy\n')
                raise
            result.update(state='succeeded', stage='Release and matching data restored; safety backup retained for switching back')
    except Exception as error:
        log = (job / 'output.log').read_text(encoding='utf-8', errors='replace') if (job / 'output.log').exists() else ''
        result.update(state='failed', stage=str(error), recovered=bool(result.get('activation_started') and 'RECOVERY: healthy' in log))
    finally:
        save(job / 'result.json', result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=('check', 'run', 'restore', 'status'))
    parser.add_argument('--job', required=True)
    parser.add_argument('--sha256')
    parser.add_argument('--size', type=int, default=0)
    parser.add_argument('--backup-id')
    parser.add_argument('--log-offset', type=int)
    args = parser.parse_args()
    if not ID.fullmatch(args.job):
        parser.error('Invalid job ID')
    if args.log_offset is not None and (args.action != 'status' or args.log_offset < -1):
        parser.error('Log offset must be -1 or non-negative and is only valid with status')
    os.umask(0o077)
    job = BASE / 'jobs' / args.job
    if args.action == 'check':
        try:
            print(json.dumps({'installed': preflight(args.size)}))
        except (OSError, ValueError, subprocess.SubprocessError) as error:
            sys.exit('Deployment preflight: ' + str(error))
    elif args.action in ('run', 'restore'):
        if args.action == 'run':
            run_job(job, args.sha256)
        else:
            restore_job(job, args.backup_id, args.sha256)
        sys.exit(0 if json.loads((job / 'result.json').read_text())['state'] == 'succeeded' else 1)
    else:
        # Once systemd reports the job has exited, the final result is already on disk.
        active = subprocess.run(['systemctl', 'is-active', '--quiet', 'media-wall-deploy-' + args.job], capture_output=True).returncode == 0
        result = json.loads((job / 'result.json').read_text()) if (job / 'result.json').exists() else {'state':'starting', 'stage':'Waiting for host job'}
        if result['state'] in ('running', 'starting') and not active:
            result.update(state='interrupted', stage='Host job is not running. Inspect its log and recovery records before retrying.')
        result['log_stream'] = 1
        if args.log_offset is not None:
            result['log_chunk'] = read_job_log(job / 'output.log', args.log_offset)
        print(json.dumps(result))


if __name__ == '__main__':
    main()
