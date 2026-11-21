import importlib.util
import json
from pathlib import Path
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('docker_lifecycle', ROOT / 'scripts/docker-lifecycle.py')
lifecycle = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lifecycle)


class LifecycleHealthTests(unittest.TestCase):
    def setUp(self):
        self.status = {'service_version': 'fixture', 'setup_required': False, 'authenticated': False}
        self.login = b'<html>Login</html>'
        owner = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(json.dumps(owner.status).encode() if self.path == '/api/auth/status' else owner.login)

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_port}'

    def test_healthy_application_and_expected_version(self):
        lifecycle.health.check(self.url, 'fixture', 3)

    def test_wrong_version_malformed_status_and_missing_login_fail(self):
        for status, login in (({**self.status, 'service_version': 'old'}, self.login),
                              ([], self.login), (self.status, b'proxy error')):
            with self.subTest(status=status, login=login):
                self.status, self.login = status, login
                with self.assertRaises(RuntimeError):
                    lifecycle.health.check(self.url, 'fixture', 0.1)

    def test_bind_path_preserves_linux_case_and_normalizes_windows(self):
        self.assertEqual(lifecycle.bind_path('E:\\ai\\test'), lifecycle.bind_path('e:/ai/test/'))
        self.assertNotEqual(lifecycle.bind_path('/data/One'), lifecycle.bind_path('/data/one'))


if __name__ == '__main__':
    unittest.main()
