"""Real Docker upgrade/recovery smoke using only fresh synthetic .local data."""
import http.cookiejar
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import uuid
from urllib.request import build_opener, HTTPCookieProcessor, Request, ProxyHandler

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('lifecycle', ROOT / 'scripts/docker-lifecycle.py')
lc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lc)


def main():
    project = 'media-wall-lifecycle-test-' + uuid.uuid4().hex[:8]
    root = ROOT / '.local' / project
    root.mkdir(parents=True)
    (root / 'data').mkdir()
    compose = root / 'compose.json'
    config = {'services': {'preview': {
        'image': 'media-wall-platform:1.4.4',
        'ports': ['127.0.0.1::8080'],
        'volumes': [{'type': 'bind', 'source': str(root / 'data'), 'target': '/data'}],
        'read_only': True, 'tmpfs': ['/tmp'], 'restart': 'no'}}}
    lc.write_json(compose, config)
    bad_image = 'media-wall-platform:lifecycle-broken-' + project.rsplit('-', 1)[1]
    (root / 'Dockerfile').write_text('FROM media-wall-platform:lifecycle-test\nUSER root\n'
        'RUN printf "from pathlib import Path\\nPath(\"/data/settings.json\").write_text(\"broken migration\")\\nraise SystemExit(1)\\n" > /app/service/app.py\n'
        'USER 10001:10001\n', encoding='utf-8')
    lc.docker('build', '-t', bad_image, root)
    state = ROOT / '.local/lifecycle' / project
    def execute(*args, success=True):
        result = subprocess.run([sys.executable, str(ROOT / 'scripts/docker-lifecycle.py'),
                                 '--project', project, '--timeout', '8', *map(str, args)],
                                capture_output=True, text=True)
        assert (result.returncode == 0) == success, result.stdout + result.stderr
        print(result.stdout, end='', flush=True)

    try:
        lc.compose(project, compose, 'up', '-d', '--no-build')
        address = lc.compose(project, compose, 'port', 'preview', '8080')
        url = 'http://' + address
        # Pin the allocated test port for recreation.
        config['services']['preview']['ports'] = [address + ':8080']
        lc.write_json(compose, config)
        lc.health.check(url, '1.4.4', 30)
        cookies = http.cookiejar.CookieJar()
        client = build_opener(ProxyHandler({}), HTTPCookieProcessor(cookies))
        with client.open(Request(url + '/api/auth/setup', data=json.dumps({
                'username': 'fixture-admin', 'password': 'synthetic-test-password'}).encode(),
                headers={'Content-Type': 'application/json'})) as response:
            assert response.status == 200
        original = json.loads((root / 'data/settings.json').read_text(encoding='utf-8'))
        def preserved(preview=True):
            assert json.loads((root / 'data/settings.json').read_text(encoding='utf-8')) == original
            with client.open(url + '/api/auth/status') as response:
                assert json.load(response)['authenticated']
            container = json.loads(lc.docker('inspect', lc.compose(project, state / 'active.json', 'ps', '-q', 'preview')))[0]
            assert ('--preview-only' in container['Config']['Cmd']) == preview

        execute('upgrade', '--compose', compose, '--image', 'media-wall-platform:lifecycle-test', '--url', url)
        preserved()
        transaction = next(p for p in state.iterdir() if p.is_dir())
        lc.compose(project, state / 'active.json', 'restart', 'preview')
        lc.health.check(url, '1.4.4', 30)
        preserved()
        execute('upgrade', '--compose', state / 'active.json', '--image', bad_image, '--url', url, success=False)
        preserved()
        execute('rollback', '--transaction', transaction)
        preserved()
        # A corrupted backup is rejected without replacing/stopping the service.
        archive = transaction / 'data.tar.gz'
        content = archive.read_bytes()
        archive.write_bytes(content + b'corrupt')
        execute('rollback', '--transaction', transaction, success=False)
        archive.write_bytes(content)
        preserved()
        # Empty synthetic connections make live mode safe without contacting HA.
        active = json.loads((state / 'active.json').read_text(encoding='utf-8'))
        active['services']['preview']['command'].remove('--preview-only')
        lc.write_json(state / 'active.json', active)
        lc.compose(project, state / 'active.json', 'up', '-d', '--no-build')
        lc.health.check(url, '1.4.4', 30)
        preserved(preview=False)
        lc.compose(project, state / 'active.json', 'stop', 'preview')
        execute('upgrade', '--compose', state / 'active.json', '--image', 'media-wall-platform:lifecycle-test', '--url', url)
        current = json.loads(lc.docker('inspect', lc.compose(project, state / 'active.json', 'ps', '-a', '-q', 'preview')))[0]
        assert not current['State']['Running']
        assert '--preview-only' not in current['Config']['Cmd']
        execute('upgrade', '--compose', state / 'active.json', '--image', bad_image, '--url', url, success=False)
        current = json.loads(lc.docker('inspect', lc.compose(project, state / 'active.json', 'ps', '-a', '-q', 'preview')))[0]
        assert not current['State']['Running']
        lc.compose(project, state / 'active.json', 'start', 'preview')
        lc.health.check(url, '1.4.4', 30)
        preserved(preview=False)
        print('PASS: actual Docker upgrade, failed migration recovery, matching-data rollback, '
              'restart/session persistence, preview/live modes, stopped-state preservation and corrupt-backup rejection.')
    finally:
        lc.compose(project, state / 'active.json' if (state / 'active.json').exists() else compose, 'down')
        lc.docker('image', 'rm', bad_image)
    print('Synthetic evidence retained:', root)


if __name__ == '__main__':
    main()
