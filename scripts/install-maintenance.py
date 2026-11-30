"""One-time host setup; does not restart/recreate the application or start the worker.

Run native setup as root. Docker setup uses the host Python with Docker access.
Generated private state and runtime copies must remain outside version control.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend', choices=('docker', 'native'), required=True)
    parser.add_argument('--directory', type=Path)
    parser.add_argument('--compose', type=Path)
    parser.add_argument('--project', default='media-wall-platform-preview')
    parser.add_argument('--url')
    args = parser.parse_args()
    os.umask(0o077)
    native = args.backend == 'native'
    if native and (not hasattr(os, 'geteuid') or os.geteuid() != 0):
        parser.error('Native installation requires root')
    directory = (args.directory or (Path('/opt/media-wall-maintenance') if native else ROOT / '.local/maintenance-host')).resolve()
    if directory.exists():
        parser.error('Maintenance directory already exists; preserve its state and use a new reviewed installation directory')
    if native and directory != Path('/opt/media-wall-maintenance'):
        parser.error('Native installation uses /opt/media-wall-maintenance')
    if not native and not args.compose:
        parser.error('Docker installation requires the reviewed Compose configuration, including live mode if applicable')
    if not native and hasattr(os, 'geteuid') and os.geteuid() != 0:
        parser.error('Linux Docker host setup requires root to assign request-directory ownership')
    directory.mkdir(parents=True, mode=0o755)
    for relative in ('scripts/maintenance-worker.py', 'scripts/github-releases.py', 'scripts/docker-lifecycle.py', 'scripts/check-health.py',
                     'deploy/native/backup.sh', 'deploy/native/upgrade.sh', 'deploy/native/rollback.sh',
                     'deploy/native/restore.sh', 'deploy/native/validate-backup.py'):
        destination = directory / relative
        destination.parent.mkdir(parents=True, exist_ok=True, mode=0o755)
        destination.write_bytes((ROOT / relative).read_bytes().replace(b'\r\n', b'\n'))
        destination.chmod(0o644)
    exchange = Path('/var/lib/media-wall-maintenance-exchange') if native else directory / 'exchange'
    state = Path('/var/lib/media-wall-maintenance') if native else directory / 'state'
    exchange.mkdir(mode=0o755)
    exchange.chmod(0o755)
    requests = exchange / 'requests'
    requests.mkdir(mode=0o700)
    state.mkdir(mode=0o700)
    config = {'backend': args.backend, 'exchange': str(exchange), 'state': str(state),
              'url': args.url or ('http://127.0.0.1:8080' if native else 'http://127.0.0.1:8084')}
    if native:
        import pwd
        user = pwd.getpwnam('media-wall')
        os.chown(requests, user.pw_uid, user.pw_gid)
        config_path = Path('/etc/media-wall-maintenance/config.json')
        config_path.parent.mkdir(mode=0o700, exist_ok=True)
        override = Path('/etc/systemd/system/media-wall.service.d/maintenance.conf')
        override.parent.mkdir(parents=True, exist_ok=True)
        override.write_text('[Service]\nEnvironment=MEDIA_WALL_MAINTENANCE_DIR=' + str(exchange) + '\nReadWritePaths=' + str(requests) + '\n')
        shutil.copyfile(ROOT / 'deploy/native/media-wall-maintenance.service', '/etc/systemd/system/media-wall-maintenance.service')
    else:
        config_path = directory / 'config.json'
        config.update(project=args.project, compose=str(directory / 'compose.json'), lifecycle_root=str(ROOT / '.local/lifecycle'))
        # Compose resolves all relative paths before saving. No shell expansion.
        result = subprocess.run(['docker', 'compose', '-p', args.project, '-f', str(args.compose.resolve()), 'config', '--format', 'json'], capture_output=True, text=True, check=True)
        compose = json.loads(result.stdout)
        if set(compose['services']) != {'preview'}:
            raise ValueError('Only the single-service deployment is supported')
        service = compose['services']['preview']
        if any(v.get('target') == '/maintenance' for v in service.get('volumes', [])):
            raise ValueError('Maintenance is already configured; inspect the existing host installation')
        # Capture the actual existing mode, environment and immutable image. Never
        # turn a running live installation into preview through a base YAML file.
        identifiers = subprocess.check_output(['docker','compose','-p',args.project,'-f',str(args.compose.resolve()),'ps','-a','-q','preview'],text=True).splitlines()
        if len(identifiers) != 1:
            raise ValueError('Install the application first; expected one existing container')
        current = json.loads(subprocess.check_output(['docker','inspect',identifiers[0]],text=True))[0]
        service.pop('build', None)
        service['image'] = current['Image']
        service['command'] = current['Config']['Cmd']
        service['entrypoint'] = current['Config']['Entrypoint'] or []
        service['environment'] = dict(value.split('=',1) for value in current['Config']['Env'])
        bindings = current['HostConfig']['PortBindings']['8080/tcp']
        if len(bindings) != 1 or bindings[0]['HostIp'] != '127.0.0.1' or not bindings[0]['HostPort']:
            raise ValueError('One fixed loopback HTTP port is required for host installation')
        service['ports'] = [{'target':8080,'published':bindings[0]['HostPort'],'host_ip':'127.0.0.1'}]
        if config['url'] != 'http://127.0.0.1:' + bindings[0]['HostPort']:
            raise ValueError('Use the actual installation loopback URL')
        data_volumes = [v for v in service.get('volumes',[]) if v.get('target') == '/data' and v.get('type') == 'bind']
        if len(data_volumes) != 1 or len(current['Mounts']) != 1:
            raise ValueError('Expected the existing single /data bind mount')
        def normalized(value):
            value=value.replace('\\','/').rstrip('/')
            if len(value)>2 and value[1:3]==':/': return '/run/desktop/mnt/host/' + value[0].lower() + value[2:].lower()
            return value
        if normalized(data_volumes[0]['source']) != normalized(current['Mounts'][0]['Source']):
            raise ValueError('Compose data path differs from the existing installation')
        service.setdefault('environment', {})['MEDIA_WALL_MAINTENANCE_DIR'] = '/maintenance'
        service.setdefault('volumes', []).append({'type':'bind', 'source':str(exchange), 'target':'/maintenance'})
        (directory / 'compose.json').write_text(json.dumps(compose, indent=2), encoding='utf-8')
        # Linux host bind mounts require the container UID to own its request inbox.
        if hasattr(os, 'geteuid'):
            os.chown(requests, 10001, 10001)
            def unit_quote(value):
                return json.dumps(str(value)).replace('%', '%%')
            unit = '[Unit]\nDescription=Media Wall Docker maintenance worker\nAfter=docker.service\nRequires=docker.service\n\n[Service]\nType=simple\n'
            unit += 'ExecStart=' + unit_quote(sys.executable) + ' ' + unit_quote(directory / 'scripts/maintenance-worker.py') + ' --config ' + unit_quote(config_path) + ' run\n'
            unit += 'Restart=on-failure\nRestartSec=5\nKillMode=control-group\nUMask=0077\n\n[Install]\nWantedBy=multi-user.target\n'
            (directory / 'media-wall-maintenance.service').write_text(unit, encoding='utf-8')
    config_path.write_text(json.dumps(config, indent=2), encoding='utf-8')
    config_path.chmod(0o600)
    print('Host setup prepared. Configuration:', config_path)
    print('Application restart and worker service activation are separate installation steps; see docs/upgrades.md.')


if __name__ == '__main__':
    main()
