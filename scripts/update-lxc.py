"""Repeatable deployment of a prepared Media Wall release to a native guest."""
import argparse
import base64
import codecs
from datetime import datetime, timezone
import ipaddress
import json
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tarfile
import time
import unicodedata
import uuid

from lxc_release import validate, SHA, ID

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ADDRESS = '192.168.1.97'
ADDRESS = DEFAULT_ADDRESS
STATE = ROOT / '.local/lxc-update'
RELEASE_DESCRIPTIONS = ROOT / 'scripts/release-descriptions.json'
SSH_OPTIONS = ['-o', 'BatchMode=yes', '-o', 'StrictHostKeyChecking=yes', '-o', 'ConnectTimeout=10',
               '-o', 'ServerAliveInterval=15', '-o', 'ServerAliveCountMax=2']


def validated_address(value):
    address = value.strip().lower()
    if address.startswith('[') and address.endswith(']'):
        address = address[1:-1]
        if ':' not in address:
            raise ValueError('Brackets are only supported around IPv6 addresses')
    if ':' in address or re.fullmatch(r'[0-9.]+', address):
        if '%' in address:
            raise ValueError('Use an IPv6 address without a zone identifier')
        return str(ipaddress.ip_address(address))
    labels = address.removesuffix('.').split('.')
    if len(address) > 253 or any(not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?', label) for label in labels):
        raise ValueError('Enter an IP address or DNS hostname, without a URL, port or username')
    return address


def ssh(*arguments):
    result = subprocess.run(['ssh', *SSH_OPTIONS, 'root@' + ADDRESS, shlex.join(map(str, arguments))],
                            capture_output=True, text=True, timeout=60)
    if result.returncode:
        detail = result.stderr.strip()
        if result.returncode == 255:
            raise RuntimeError('SSH connection failed. Check connectivity, the saved host key and key-based root access. ' + detail)
        raise RuntimeError(f'Guest command failed (exit {result.returncode}): {detail or "no error details returned"}')
    return result.stdout.strip()


def copy(source, destination):
    source = Path(source).resolve()
    host = f'[{ADDRESS}]' if ':' in ADDRESS else ADDRESS
    result = subprocess.run(['scp', *SSH_OPTIONS, './' + source.name, 'root@' + host + ':' + destination],
                            cwd=source.parent, capture_output=True, text=True, timeout=300)
    if result.returncode:
        raise RuntimeError('File transfer failed; the application has not been activated by this transfer.')


def copy_helper(source, destination, job):
    # Repository files may use CRLF on Windows; Bash requires LF on the LXC.
    staged = STATE / 'transfers' / job / Path(source).name
    staged.parent.mkdir(parents=True, exist_ok=True)
    staged.write_bytes(Path(source).read_bytes().replace(b'\r\n', b'\n'))
    copy(staged, destination)


def write_json(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8')
    os.replace(temporary, path)


def package_record(package):
    package = Path(package).resolve(strict=True)
    sidecar = Path(str(package) + '.sha256')
    parts = sidecar.read_text(encoding='utf-8').strip().split(maxsplit=1)
    if len(parts) != 2 or not SHA.fullmatch(parts[0]) or parts[1].lstrip('*') != package.name:
        raise ValueError('Expected a SHA-256 sidecar naming this package exactly')
    return package, validate(package, parts[0])


def package_catalog():
    packages, invalid = [], []
    for path in sorted((ROOT / '.local/releases').glob('*.tar.gz'), key=lambda p:p.stat().st_mtime, reverse=True):
        try:
            package, record = package_record(path)
            packages.append({'action':'install', 'package':str(package), 'release':record['release_id'], 'sha256':record['sha256']})
        except (OSError, ValueError, tarfile.TarError):
            invalid.append(path.name)
    return packages, invalid


def host_inventory():
    # Read-only query: no uploaded scripts, staging directories or service changes.
    return json.loads(ssh('python3', '-c', (ROOT / 'scripts/lxc_inventory.py').read_text(encoding='utf-8')))


def version_choices(packages, inventory):
    backups = inventory['backups']
    backed_up = {item['release'] for item in backups}
    staged = inventory.get('staged', {})
    choices = [item for item in packages if item['release'] != inventory['installed']
               and item['release'] not in backed_up
               and (item['release'] not in staged or staged[item['release']] == item.get('sha256'))]
    choices += [{'action':'restore', **item} for item in backups]
    return choices


def release_label(release, descriptions):
    description = descriptions.get(release)
    return f'{release} — {description}' if description else release


def show_versions(choose=True, validate_only=False):
    descriptions = json.loads(RELEASE_DESCRIPTIONS.read_text(encoding='utf-8'))
    packages, invalid = package_catalog()
    if validate_only:
        choices = packages
        print('Local release packages - validation only; no server connection')
    else:
        inventory = host_inventory()
        print(f'Media Wall versions - {ADDRESS}\nInstalled: ' + release_label(inventory['installed'], descriptions))
        choices = version_choices(packages, inventory)
        staged = inventory.get('staged', {})
        blocked = sorted({item['release'] for item in packages if item['release'] in staged
                          and staged[item['release']] != item['sha256']})
        if blocked:
            print('Unavailable staged releases (no matching verification receipt): ' + ', '.join(blocked))
        if inventory.get('unavailable_backups'):
            print('Unavailable backups (missing or invalid metadata): ' + ', '.join(inventory['unavailable_backups']))
    for index, item in enumerate(choices, 1):
        label = release_label(item['release'], descriptions)
        if item['action'] == 'install':
            print(f"  {index}. {'Validate' if validate_only else 'Install'} {label} - {Path(item['package']).name}")
        else:
            timestamp = datetime.fromisoformat(item['created']).strftime('%Y-%m-%d %H:%M UTC')
            print(f"  {index}. Restore {label} - snapshot {timestamp}")
            if not choose:
                print('     Backup ID: ' + item['id'])
    if invalid:
        print(('Not selectable (invalid or incompatible packages): ' + ', '.join(invalid)) if not choose
              else f'{len(invalid)} incompatible or invalid packages hidden. Use -ListVersions for details.')
    if not choices:
        print('No selectable releases or complete backups were found.')
        return None
    if not choose:
        return None
    if not validate_only:
        print('Restore replaces saved data with the selected snapshot. Later changes are retained in a new safety backup.')
        print('Selecting a number starts that operation. No version is selected automatically.')
    while True:
        answer = input('Select a version [0 = cancel]: ').strip()
        if answer == '0':
            return None
        if answer.isdecimal() and 1 <= int(answer) <= len(choices):
            return choices[int(answer)-1]
        print('Enter one of the listed numbers, or 0 to cancel.')


def watch(job, log, *, resume=False):
    if not ID.fullmatch(job):
        raise ValueError('Invalid saved job ID')
    runner = '/root/media-wall-deploy/jobs/' + job + '/lxc_deploy_remote.py'
    previous = None
    offset = None
    line_open = False
    decoder = codecs.getincrementaldecoder('utf-8')(errors='replace')
    started = last_output = time.monotonic()
    while True:
        options = () if offset is None else ('--log-offset', offset)
        result = json.loads(ssh('python3', runner, 'status', '--job', job, *options))
        finished = result['state'] not in ('running', 'starting')
        chunk = result.get('log_chunk')
        if chunk is not None:
            offset = chunk['offset']
            output = decoder.decode(base64.b64decode(chunk['data']), final=finished and not chunk['more'])
            output = ''.join(char for char in output
                             if char in '\n\t' or unicodedata.category(char) not in ('Cc', 'Cf'))
            if output:
                encoding = sys.stdout.encoding or 'utf-8'
                print(output.encode(encoding, errors='backslashreplace').decode(encoding), end='', flush=True)
                line_open = not output.endswith('\n')
                last_output = time.monotonic()
            if chunk['more']:
                continue
        stage = result.get('stage', result['state'])
        if stage != previous and (finished or not line_open) and not (
            finished and offset is None and result.get('log_stream') == 1
        ):
            if line_open:
                print(flush=True)
                line_open = False
            log(stage)
            previous = stage
            last_output = time.monotonic()
        if offset is None and result.get('log_stream') == 1:
            offset = -1 if resume else 0
            continue
        if finished:
            if result.get('maintenance'):
                log(result['maintenance'])
            if result.get('backup'):
                log('Backup: ' + result['backup'])
            if result.get('recovered'):
                log('Previous release and matching data were recovered. The update itself failed.')
            log('Host log: /root/media-wall-deploy/jobs/' + job + '/output.log')
            return result
        if time.monotonic() - last_output >= 30:
            if line_open:
                print(flush=True)
                line_open = False
            elapsed = int(time.monotonic() - started)
            minutes, seconds = divmod(elapsed, 60)
            log(f'Still working: {stage} ({minutes}:{seconds:02d} elapsed)')
            last_output = time.monotonic()
        time.sleep(3)


def deploy(package, record, selection, log):
    # Reattach before starting any new job. A broken connection is never success.
    job = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex[:10]
    remote = '/root/media-wall-deploy/jobs/' + job
    log(f'Connecting to {ADDRESS} and preparing a private deployment job')
    ssh('sh', '-c', 'umask 077; mkdir -p ' + remote)
    for name in ('lxc_deploy_remote.py', 'lxc_release.py', 'lxc_inventory.py'):
        copy(ROOT / 'scripts' / name, remote + '/' + name)
    runner = remote + '/lxc_deploy_remote.py'
    baseline = json.loads(ssh('python3', runner, 'check', '--job', job, '--size', record['bytes']))
    log('Installed: ' + baseline['installed'])
    log('Selected:  ' + record['release_id'])
    log('Transferring the verified package')
    copy(package, remote + '/package.tar.gz')
    selection.update(job=job, address=ADDRESS)
    write_json(STATE / 'selected.json', selection)
    # A transient systemd service survives loss of SSH or the local window.
    ssh('systemd-run', '--quiet', '--collect', '--unit=media-wall-deploy-' + job,
        '--property=Type=exec', '--property=UMask=0077', '--property=Environment=PYTHONDONTWRITEBYTECODE=1',
        'python3', runner, 'run', '--job', job, '--sha256', record['sha256'])
    outcome = watch(job, log)
    success = outcome['state'] == 'succeeded'
    if safe_to_clear(outcome):
        selection.pop('job', None)
        write_json(STATE / 'selected.json', selection)
    return success


def restore(selection, log):
    job = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex[:10]
    remote = '/root/media-wall-deploy/jobs/' + job
    ssh('sh', '-c', 'umask 077; mkdir -p ' + remote + '/tools/deploy/native ' + remote + '/tools/scripts')
    for name in ('lxc_deploy_remote.py', 'lxc_release.py', 'lxc_inventory.py'):
        copy(ROOT / 'scripts' / name, remote + '/' + name)
    for name in ('rollback.sh', 'backup.sh', 'restore.sh', 'validate-backup.py'):
        copy_helper(ROOT / 'deploy/native' / name, remote + '/tools/deploy/native/' + name, job)
    copy(ROOT / 'scripts/check-health.py', remote + '/tools/scripts/check-health.py')
    selection.update(job=job, address=ADDRESS)
    write_json(STATE / 'selected.json', selection)
    runner = remote + '/lxc_deploy_remote.py'
    log('Restoring ' + selection['release'] + ' with data from ' + selection['created'])
    ssh('systemd-run', '--quiet', '--collect', '--unit=media-wall-deploy-' + job,
        '--property=Type=exec', '--property=UMask=0077', '--property=Environment=PYTHONDONTWRITEBYTECODE=1',
        'python3', runner, 'restore', '--job', job, '--backup-id', selection['id'], '--sha256', selection['sha256'])
    outcome = watch(job, log)
    success = outcome['state'] == 'succeeded'
    if safe_to_clear(outcome):
        selection.pop('job', None)
        write_json(STATE / 'selected.json', selection)
    return success


def safe_to_clear(outcome):
    return outcome['state'] == 'succeeded' or (outcome['state'] == 'failed' and
            (outcome.get('recovered') or not outcome.get('activation_started')))


def main():
    global ADDRESS
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--package', type=Path)
    mode.add_argument('--restore', metavar='BACKUP_ID')
    mode.add_argument('--list', action='store_true')
    mode.add_argument('--set-address', metavar='HOST')
    parser.add_argument('--validate-only', action='store_true')
    args = parser.parse_args()
    if args.validate_only and (args.restore or args.set_address is not None):
        parser.error('--validate-only is for local source packages')
    STATE.mkdir(parents=True, exist_ok=True)
    # Cross-process OS lock releases on exit/crash, unlike a stale sentinel file.
    with (STATE / 'local.lock').open('a+b') as lock:
        if os.name == 'nt':
            import msvcrt
            lock.write(b'0'); lock.flush(); lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.validate_only:
            if args.list:
                show_versions(choose=False, validate_only=True)
                return 0
            chosen = {'package':str(args.package)} if args.package else show_versions(validate_only=True)
            if not chosen:
                return 0
            _, record = package_record(chosen['package'])
            print('VALID: ' + record['release_id'] + ' - SHA-256 ' + record['sha256'])
            return 0
        address_path = STATE / 'address.json'
        if args.set_address is not None:
            ADDRESS = validated_address(args.set_address)
            write_json(address_path, {'address': ADDRESS})
            print(f'Saved updater address: {ADDRESS}')
            return 0
        ADDRESS = validated_address(json.loads(address_path.read_text(encoding='utf-8'))['address']
                                    if address_path.exists() else DEFAULT_ADDRESS)
        if args.list:
            show_versions(choose=False)
            return 0
        selected_path = STATE / 'selected.json'
        previous = json.loads(selected_path.read_text(encoding='utf-8')) if selected_path.exists() else {}
        log_path = STATE / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ-') + uuid.uuid4().hex[:6] + '.log')
        with log_path.open('x', encoding='utf-8') as stream:
            def log(message):
                print(message, flush=True)
                stream.write(message + '\n'); stream.flush()
            log(f'Media Wall deployment - {ADDRESS}')
            log('Local log: ' + str(log_path))
            selection = None
            try:
                if previous.get('job'):
                    job_address = validated_address(previous.get('address', DEFAULT_ADDRESS))
                    if job_address != ADDRESS:
                        log(f'Pending job belongs to {job_address}. Set that address to resume before deploying.')
                        return 1
                    log('Checking the previously started host job: ' + previous['job'])
                    outcome = watch(previous['job'], log, resume=True)
                    if not safe_to_clear(outcome):
                        log('Inspect and recover the host before clearing the saved job in selected.json.')
                        return 1
                    previous.pop('job', None)
                    write_json(selected_path, previous)
                    if outcome['state'] != 'succeeded' or not (args.package or args.restore):
                        return 0 if outcome['state'] == 'succeeded' else 1
                if args.package:
                    selection = {'action':'install', 'package':str(args.package)}
                elif args.restore:
                    matches = [item for item in host_inventory()['backups'] if item['id'] == args.restore]
                    if not matches:
                        raise ValueError('Selected backup is unavailable; list versions again')
                    selection = {'action':'restore', **matches[0]}
                else:
                    selection = show_versions()
                if not selection:
                    log('Cancelled; no release was changed.')
                    return 0
                if selection['action'] == 'restore':
                    log('Restore replaces saved data with the selected snapshot and creates a safety backup first.')
                    write_json(selected_path, selection)
                    return 0 if restore(selection, log) else 1
                package, record = package_record(selection['package'])
                if selection.get('sha256') and selection['sha256'] != record['sha256']:
                    raise ValueError('The package changed after it was listed; choose again')
                selection.update(package=str(package), sha256=record['sha256'])
                write_json(selected_path, selection)
                return 0 if deploy(package, record, selection, log) else 1
            except (OSError, RuntimeError, ValueError, tarfile.TarError, subprocess.SubprocessError) as error:
                log('NOT COMPLETE: ' + str(error))
                if (selection or {}).get('job') or previous.get('job'):
                    log('A saved host job may still be running. Run the same command to check its status.')
                else:
                    log('No activation or restore job was started.')
                return 1


if __name__ == '__main__':
    if sys.version_info < (3, 11):
        sys.exit('Python 3.11 or newer is required.')
    try:
        sys.exit(main())
    except (OSError, ValueError, RuntimeError, tarfile.TarError, EOFError) as error:
        sys.exit('Update not started: ' + str(error))
