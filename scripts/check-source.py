"""Run repository checks with locally installed tools and isolated Docker data."""
import argparse
import importlib.util
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def run(*args, capture=False):
    if not capture:
        print('+', *args, flush=True)
    return subprocess.run(args, cwd=ROOT, check=True, text=True, capture_output=capture).stdout


def source_audit(files):
    spec = importlib.util.spec_from_file_location('release', ROOT / 'scripts/build-release.py')
    release = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(release)
    source = release.release_files(ROOT, files)
    print('Source path and credential-pattern checks passed.', flush=True)
    return source


def docker_checks(source):
    compose = ('docker', 'compose', '-f', 'deploy/docker/compose.yaml')
    run(*compose, 'config', '--quiet')
    run(*compose, '-f', 'deploy/docker/compose.live.yaml', 'config', '--quiet')
    fixture = 'media-wall-source-check-' + uuid.uuid4().hex[:12]
    try:
        (ROOT / '.local').mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=ROOT / '.local', prefix='source-check-') as directory:
            context = Path(directory)
            for name, content in source.items():
                path = context / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
            run('docker', 'build', '-f', str(context / 'deploy/docker/Dockerfile'),
                '-t', fixture, directory)
        run('docker', 'run', '--detach', '--name', fixture, '--network', 'none',
            '--read-only', '--tmpfs', '/data:uid=10001,gid=10001', fixture)
        run('docker', 'exec', fixture, 'python', 'scripts/check-health.py',
            '--version-file', 'service/version.py', '--timeout', '30')
    finally:
        for command in [('container', 'rm', '-f'), ('image', 'rm')]:
            subprocess.run(['docker', *command, fixture], cwd=ROOT, capture_output=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--eslint', default='.local/check-tools/node_modules/eslint/bin/eslint.js')
    parser.add_argument('--shellcheck', default='shellcheck')
    parser.add_argument('--skip-dependency-audit', action='store_true')
    args = parser.parse_args()
    files = sorted(set(run('git', 'ls-files', '--cached', '--others',
                           '--exclude-standard', '-z', capture=True).split('\0')) - {''})
    source = source_audit(files)
    run(sys.executable, '-m', 'ruff', 'check', '--no-cache', '--select', 'F63,F7,F82',
        *(name for name in files if name.endswith('.py')))
    run('node', args.eslint, *(name for name in files if name.endswith(('.js', '.mjs', '.cjs'))))
    run(args.shellcheck, '--severity=warning', *(name for name in files if name.endswith('.sh')))
    run(sys.executable, '-m', 'unittest', 'discover', '-s', 'tests')
    for name in files:
        if name.startswith('tests/test_') and name.endswith('.js'):
            run('node', name)
    docker_checks(source)
    if not args.skip_dependency_audit:
        run(sys.executable, '-m', 'pip_audit', '--require-hashes', '-r', 'requirements-native.lock')


if __name__ == '__main__':
    main()
