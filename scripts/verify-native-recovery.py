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
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def main():
    if not (Path('/.dockerenv').is_file() and os.geteuid() == 0 and
            os.environ.get('MEDIA_WALL_DISPOSABLE_NATIVE_TEST') == '1'):
        sys.exit('Requires an explicitly opted-in disposable root container.')
    if any(Path(p).exists() for p in ('/opt/media-wall', '/etc/media-wall', '/var/lib/media-wall')):
        sys.exit('Refusing an existing native installation.')
    source = Path(__file__).resolve().parents[1]
    scripts = Path('/tmp/native-test/deploy/native')
    scripts.mkdir(parents=True)
    health_script = scripts.parents[1] / 'scripts/check-health.py'
    health_script.parent.mkdir()
    health_script.write_bytes((source / 'scripts/check-health.py').read_bytes())
    os.environ['MEDIA_WALL_HEALTH_TIMEOUT'] = '3'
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
    for release in ('r1', 'r2', 'broken'):
        root = Path('/opt/media-wall/releases') / release
        (root / '.venv/bin').mkdir(parents=True)
        (root / 'service').mkdir()
        (root / 'service/version.py').write_text(f"VERSION = '{release}'\n")
        # A native runtime symlink must stay inside the backed-up interpreter tree.
        interpreter = Path('/opt/media-wall/python/python')
        if not interpreter.exists():
            interpreter.write_text('#!/bin/sh\nexit 0\n')
            interpreter.chmod(0o755)
        (root / '.venv/bin/python').symlink_to(interpreter)
    Path('/etc/media-wall/display-service.yaml').write_text('media: {sources: []}\n')
    data = Path('/var/lib/media-wall/settings.json')
    data.write_text('{"synthetic":true}')
    class HealthHandler(BaseHTTPRequestHandler):
        def do_GET(self):
            release = Path('/opt/media-wall/current').resolve().name
            if release == 'broken':
                data.write_text('{"failed_migration":true}')
            status = 503 if release == 'broken' or not read_state()['active'] else 200
            self.send_response(status)
            self.end_headers()
            self.wfile.write(json.dumps({'service_version': release, 'setup_required': False,
                                        'authenticated': False}).encode() if self.path == '/api/auth/status'
                             else b'<html>Fixture login</html>')

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', 0), HealthHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    health_url = f'http://127.0.0.1:{server.server_port}'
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
    run('backup.sh', '/tmp/native-backups/before-r2.tar.gz')
    run('activate.sh', 'r2', '--preview-only')
    data.write_text('{"new_schema":true}')
    run('rollback.sh', '/tmp/native-backups/before-r2.tar.gz', '/tmp/native-backups/rollback.tar.gz', health_url)
    assert Path('/opt/media-wall/current').resolve().name == 'r1'
    assert data.read_text() == '{"synthetic":true}'
    assert Path('/etc/systemd/system/media-wall.service.d/staging.conf').exists()
    run('activate.sh', 'r2')
    assert not Path('/etc/systemd/system/media-wall.service.d/staging.conf').exists()
    results.append('release switch/rollback preserves preview mode; explicit activation removes preview override')
    for active in (False, True):
        for preview in (False, True):
            run('activate.sh', 'r1', *(['--preview-only'] if preview else []))
            state(active)
            archive = f'/tmp/native-backups/upgrade-{active}-{preview}.tar.gz'
            unit = Path('/etc/systemd/system/media-wall.service').read_bytes()
            run('upgrade.sh', 'r2', archive, health_url)
            assert Path('/opt/media-wall/current').resolve().name == 'r2'
            assert read_state()['active'] == active
            assert Path('/etc/systemd/system/media-wall.service.d/staging.conf').exists() == preview
            assert Path('/etc/systemd/system/media-wall.service').read_bytes() == unit
            run('upgrade.sh', 'broken', f'/tmp/native-backups/failure-{active}-{preview}.tar.gz', health_url, success=False)
            assert Path('/opt/media-wall/current').resolve().name == 'r2'
            assert data.read_text() == '{"synthetic":true}'
            assert read_state()['active'] == active
            assert Path('/etc/systemd/system/media-wall.service.d/staging.conf').exists() == preview
    results.append('healthy upgrades and failed-health recovery restore matching data and preserve both modes/service states')
    # Exercise the host worker against the same disposable native fixtures.
    import importlib.util
    spec = importlib.util.spec_from_file_location('native_maintenance_worker', source / 'scripts/maintenance-worker.py')
    host = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(host)
    subprocess.run([sys.executable, str(source / 'scripts/install-maintenance.py'), '--backend', 'native'], check=True, capture_output=True)
    host.ROOT = Path('/opt/media-wall-maintenance')
    for release in ('r1', 'r2', 'broken'):
        Path('/opt/media-wall/releases', release, 'service/maintenance.py').write_text('PROTOCOL_VERSION = 1\n')
    worker_config = json.loads(Path('/etc/media-wall-maintenance/config.json').read_text())
    worker_config['url'] = health_url
    worker = host.Worker(worker_config)
    for release in ('r1', 'r2', 'broken'):
        worker.register(release, '/opt/media-wall/releases/' + release)
    state(True)
    worker.execute({'action':'backup', 'target':'', 'request_id':'a'*32})
    assert worker.operation['state'] == 'succeeded', worker.operation
    worker.execute({'action':'update', 'target':'r1', 'request_id':'b'*32})
    assert worker.operation['state'] == 'succeeded', worker.operation
    worker.execute({'action':'restore', 'target':'a'*32, 'request_id':'c'*32})
    assert worker.operation['state'] == 'succeeded', worker.operation
    assert Path('/opt/media-wall/current').resolve().name == 'r2'
    worker.execute({'action':'update', 'target':'broken', 'request_id':'d'*32})
    assert worker.operation['state'] == 'failed', worker.operation
    assert 'recovered and checked' in worker.operation['message']
    assert data.read_text() == '{"synthetic":true}'
    assert read_state()['active']
    results.append('native host worker backup/update/restore/failed-update recovery and exact installed identity checks')
    server.shutdown()
    print(json.dumps({'passed': results, 'systemctl': 'simulated', 'runtime_install': 'not exercised'}, indent=2))


if __name__ == '__main__':
    main()
