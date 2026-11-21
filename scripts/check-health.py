"""Check the local application contract without credentials or provider access."""
import argparse
import ast
import json
import time
from urllib.request import build_opener, ProxyHandler


def source_version(path):
    for node in ast.parse(path.read_text(encoding='utf-8')).body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == 'VERSION' for t in node.targets):
            return ast.literal_eval(node.value)
    raise ValueError('Missing source VERSION')


def check(url, version, timeout=60):
    opener = build_opener(ProxyHandler({}))
    deadline = time.monotonic() + timeout
    consecutive = 0
    while time.monotonic() < deadline:
        try:
            with opener.open(url.rstrip('/') + '/api/auth/status', timeout=2) as response:
                state = json.load(response)
            if (not isinstance(state, dict) or state.get('service_version') != version or
                    not isinstance(state.get('setup_required'), bool) or
                    state.get('authenticated') is not False):
                raise ValueError('Unexpected application status')
            with opener.open(url.rstrip('/') + '/login', timeout=2) as response:
                if response.status != 200 or b'<html' not in response.read().lower():
                    raise ValueError('Login page unavailable')
            consecutive += 1
            if consecutive == 2:
                return
        except (OSError, ValueError):
            consecutive = 0
        time.sleep(1)
    raise RuntimeError('Application health check failed (HTTP status/login/version); inspect local service logs.')


if __name__ == '__main__':
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8080')
    parser.add_argument('--version-file', type=Path, required=True)
    parser.add_argument('--timeout', type=int, default=60)
    args = parser.parse_args()
    check(args.url, source_version(args.version_file), args.timeout)
    print('Application health verified.')
