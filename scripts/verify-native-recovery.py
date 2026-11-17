"""Run native helpers in a disposable container with simulated systemctl.

Never run this against a VM or a persistent container. Absolute native paths
are synthetic fixtures; this checks Bash/filesystem behavior, not systemd.
"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile


def main():
    if not (Path('/.dockerenv').is_file() and os.geteuid() == 0 and
            os.environ.get('MEDIA_WALL_DISPOSABLE_NATIVE_TEST') == '1'):
        sys.exit('Requires an explicitly opted-in disposable root container.')
    if any(Path(p).exists() for p in ('/opt/media-wall', '/etc/media-wall', '/var/lib/media-wall')):
        sys.exit('Refusing an existing native installation.')
    source = Path(__file__).resolve().parents[1]
    scripts = Path('/tmp/native-scripts')
    scripts.mkdir()
    for path in (source / 'deploy/native').iterdir():
        if path.is_file():
            (scripts / path.name).write_bytes(path.read_bytes().replace(b'\r\n', b'\n'))
    controller = Path('/tmp/native-systemctl')
    controller.mkdir()
    (controller / 'systemctl').write_text('''#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
path = Path('/tmp/native-systemctl/state.json')
state = json.loads(path.read_text())
args = sys.argv[1:]
state['calls'].append(args)
command = args[0]
code = 0
if command == 'is-active': code = 0 if state['active'] else 3
elif command == 'stop': state['active'] = False
elif command == 'start' or command == 'enable' and '--now' in args:
    if not any('timer' in arg for arg in args): state['active'] = True
elif command == 'show':
    print('--preview-only' if Path('/etc/systemd/system/media-wall.service.d/staging.conf').exists() else '')
path.write_text(json.dumps(state))
sys.exit(code)
''')
    (controller / 'systemctl').chmod(0o755)
    state_path = controller / 'state.json'
    os.environ['PATH'] = str(controller) + ':' + os.environ['PATH']

    def state(active):
        state_path.write_text(json.dumps({'active': active, 'calls': []}))

    def read_state():
        return json.loads(state_path.read_text())

    def run(script, *args, success=True):
        result = subprocess.run(['bash', str(scripts / script), *map(str, args)],
                                capture_output=True, text=True)
        assert (result.returncode == 0) == success, (script, result.stdout, result.stderr)
        return result

    for directory in ('/etc/media-wall', '/var/lib/media-wall',
                      '/opt/media-wall/python', '/opt/media-wall/tools',
                      '/etc/systemd/system/media-wall.service.d', '/tmp/native-backups'):
        Path(directory).mkdir(parents=True, exist_ok=True)
    if subprocess.run(['id', 'media-wall'], capture_output=True).returncode:
        subprocess.run(['groupadd', '--system', 'media-wall'], check=True)
        subprocess.run(['useradd', '--system', '--gid', 'media-wall', 'media-wall'], check=True)
    for release in ('r1', 'r2'):
        root = Path('/opt/media-wall/releases') / release
        (root / '.venv/bin').mkdir(parents=True)
        # A native runtime symlink must stay inside the backed-up interpreter tree.
        interpreter = Path('/opt/media-wall/python/python')
        if not interpreter.exists():
            interpreter.write_text('#!/bin/sh\nexit 0\n')
            interpreter.chmod(0o755)
        (root / '.venv/bin/python').symlink_to(interpreter)
    Path('/etc/media-wall/display-service.yaml').write_text('media: {sources: []}\n')
    data = Path('/var/lib/media-wall/settings.json')
    data.write_text('{"synthetic":true}')
    Path('/var/lib/media-wall/sessions.json').write_text('{"fixture":"session"}')
    # The reset helper uses the active release's CLI. Record its exact arguments.
    interpreter.write_text('#!/bin/sh\nprintf "%s\\n" "$@" > /tmp/native-python-args\nid -u > /tmp/native-python-uid\nexit 0\n')
    interpreter.chmod(0o755)
    state(False)
    run('activate.sh', 'r1', '--unknown', success=False)
    assert not read_state()['calls']
    run('activate.sh', 'r1', '--preview-only')
    assert Path('/opt/media-wall/current').resolve().name == 'r1'
    assert '--preview-only' in Path('/etc/systemd/system/media-wall.service.d/staging.conf').read_text()
    assert Path('/usr/local/sbin/media-wall-reset-admin').stat().st_mode & 0o111
    results = ['activation rejects unknown mode before mutation; preview override installed']
    for active in (False, True):
        state(active)
        run('media-wall-reset-admin')
        assert read_state()['active'] == active
        arguments = Path('/tmp/native-python-args').read_text().splitlines()
        assert arguments == ['-m', 'service.app', '--config', '/etc/media-wall/display-service.yaml',
                             '--data', '/var/lib/media-wall', '--reset-admin']
        assert int(Path('/tmp/native-python-uid').read_text()) == int(
            subprocess.check_output(['id', '-u', 'media-wall'], text=True))
    results.append('SSH reset command uses supported CLI and preserves running/stopped state')
    for active in (False, True):
        state(active)
        archive = Path(f'/tmp/native-backups/state-{active}.tar.gz')
        run('backup.sh', archive)
        assert read_state()['active'] == active
        assert archive.stat().st_mode & 0o077 == 0
        assert archive.with_name(archive.name + '.sha256').stat().st_mode & 0o077 == 0
        with tarfile.open(archive) as backup:
            assert backup.extractfile('var/lib/media-wall/sessions.json').read() == b'{"fixture":"session"}'
        data.write_text('{"changed":true}')
        Path('/etc/media-wall/later-setting').write_text('must not survive restore')
        state(active)
        run('restore.sh', archive)
        assert data.read_text() == '{"synthetic":true}'
        assert not Path('/etc/media-wall/later-setting').exists()
        assert read_state()['active'] == active
        assert not any(call[0] == 'enable' for call in read_state()['calls'])
        results.append(f'backup/restore preserves {"running" if active else "stopped"} state, private config/data/sessions')
    # Backup failure restores the state; checksum/path failures never stop service.
    state(True)
    run('backup.sh', '/tmp/no-such-backup-directory/fail.tar.gz', success=False)
    assert read_state()['active']
    archive = Path('/tmp/native-backups/state-True.tar.gz')
    archive.with_name(archive.name + '.sha256').write_text('0' * 64 + '  ' + archive.name + '\n')
    state(True)
    run('restore.sh', archive, success=False)
    assert not read_state()['calls']
    results.append('failed backup restarts service; failed checksum leaves service untouched')
    for name in ('etc/media-wall-other/fixture', 'etc/systemd/system/media-wall-evil.service'):
        bad = Path('/tmp/native-backups/bad.tar.gz')
        with tarfile.open(bad, 'w:gz') as backup:
            backup.addfile(tarfile.TarInfo(name))
        bad.with_name(bad.name + '.sha256').write_text(hashlib.sha256(bad.read_bytes()).hexdigest() + '  bad.tar.gz\n')
        state(True)
        run('restore.sh', bad, success=False)
        assert not read_state()['calls']
    results.append('archive allowlist rejects similarly named paths before service stop')
    state(True)
    run('activate.sh', 'r2', '--preview-only')
    run('rollback.sh', 'r1', '/tmp/native-backups/rollback.tar.gz')
    assert Path('/opt/media-wall/current').resolve().name == 'r1'
    assert Path('/etc/systemd/system/media-wall.service.d/staging.conf').exists()
    run('activate.sh', 'r2')
    assert not Path('/etc/systemd/system/media-wall.service.d/staging.conf').exists()
    results.append('release switch/rollback preserves preview mode; explicit activation removes preview override')
    print(json.dumps({'passed': results, 'systemctl': 'simulated', 'runtime_install': 'not exercised'}, indent=2))


if __name__ == '__main__':
    main()
