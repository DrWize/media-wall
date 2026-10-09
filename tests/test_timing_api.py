import tempfile
import unittest
import requests

from service.admin_client import AdminClient
from service.settings import SettingsStore
from service.web import start_preview


class TimingAPITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = SettingsStore(self.temp.name)
        self.settings.create_admin(self.settings.setup_code_for_startup(), 'admin', 'long-password-test')
        self.settings.update_from_public({'displays': [{'id': 'test', 'type': 'web', 'name': 'Test'}]})
        self.server = start_preview(port=0, host='127.0.0.1', settings=self.settings)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def test_read_access_write_validation_and_display_scope(self):
        self.assertEqual(requests.get(self.base + '/api/timings', timeout=4).status_code, 401)
        display = self.settings.snapshot()['displays'][0]
        cookies = {'wall_test': display['web_token']}
        self.assertEqual(requests.get(self.base + '/api/timings', cookies=cookies, timeout=4).status_code, 401)
        batch = {'records': [{'event': 'plants.browser_dom_render', 'seconds': 0.125, 'token': 'private'}]}
        endpoint = self.base + '/api/wall/test/timings'
        self.assertEqual(requests.post(endpoint, json=batch, timeout=4).status_code, 403)
        self.assertEqual(requests.post(endpoint, json=batch, cookies=cookies,
                                     headers={'Sec-Fetch-Site': 'cross-site'}, timeout=4).status_code, 403)
        self.assertEqual(requests.post(endpoint, json=batch, cookies=cookies, timeout=4).status_code, 200)
        admin = AdminClient(self.base)
        self.addCleanup(admin.close)
        admin.login('admin', 'long-password-test')
        records = admin.request('GET', '/api/timings')['records']
        self.assertEqual(records[0]['display'], 'Test')
        self.assertNotIn('token', records[0])
        self.assertEqual(records[0]['origin'], 'browser')
        # Admin uploads still require CSRF, even with a valid login cookie.
        self.assertEqual(admin.session.post(self.base + '/api/timings', json=batch, timeout=4).status_code, 403)
        admin.request('POST', '/api/timings', batch)
        self.assertEqual(len(admin.request('GET', '/api/timings')['records']), 2)
        self.assertEqual(admin.request('GET', '/api/timings?category=poster')['records'], [])
        self.settings.rotate_web_token('test')
        self.assertEqual(requests.post(endpoint, json=batch, cookies=cookies, timeout=4).status_code, 403)

    def test_correlated_completions_are_scoped_and_persisted(self):
        display = self.settings.snapshot()['displays'][0]
        cookies = {'wall_test': display['web_token']}
        self.settings.update_from_public({'display': {'modules': ['media', 'watercan']}})
        endpoint = self.base + '/api/wall/test/operations'
        report = {'operation_id': 'a' * 32, 'client_id': 'b' * 32, 'action': 'page_start'}
        self.assertEqual(requests.post(endpoint, json=report, timeout=4).status_code, 403)
        self.assertTrue(requests.post(endpoint, json=report, cookies=cookies, timeout=4).json()['accepted'])
        done = {**report, 'action': 'finish', 'outcome': 'ready', 'seconds': 1.5, 'cache_hits': 5}
        self.assertFalse(requests.post(endpoint, json={**done, 'client_id': 'c' * 32}, cookies=cookies, timeout=4).json()['accepted'])
        self.assertTrue(requests.post(endpoint, json=done, cookies=cookies, timeout=4).json()['accepted'])
        self.assertFalse(requests.post(endpoint, json=done, cookies=cookies, timeout=4).json()['accepted'])
        row = self.server.timing_log.recent(1, 'totals')[0]
        self.assertEqual(row['event'], 'plants.page_total')
        self.assertEqual(row['cache_hits'], 5)
        self.assertEqual(row['seconds'], 1.5)
        self.assertEqual(requests.post(endpoint, json={**done, 'seconds': -1}, cookies=cookies, timeout=4).status_code, 400)
