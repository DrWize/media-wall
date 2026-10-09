import socket
import unittest
from unittest.mock import Mock, call, patch

import requests
from service.panel_http import AddressCache, PanelSession


def address(ip):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (ip, 80))]


class PanelHTTPTests(unittest.TestCase):
    def setUp(self):
        self.clock = Mock(return_value=100)
        self.resolver = Mock(return_value=address('192.0.2.10'))
        self.cache = AddressCache(resolver=self.resolver, clock=self.clock)
        self.session = PanelSession(self.cache)
        self.addCleanup(self.session.close)

    @patch('requests.Session.request')
    def test_sd_upload_commit_status_share_resolution_and_keep_host(self, request):
        data = b'artwork'
        for method, path in [('GET', '/sd/status'), ('POST', '/sd/file'), ('POST', '/sd/commit')]:
            self.session.request(method, 'http://panel.local:8080' + path,
                                 headers={'X-Test': 'value'}, data=data, timeout=30)
        self.resolver.assert_called_once_with('panel.local', 8080, family=socket.AF_INET, type=socket.SOCK_STREAM)
        for call in request.call_args_list:
            self.assertTrue(call.args[1].startswith('http://192.0.2.10:8080/sd/'))
            self.assertEqual(call.kwargs['headers']['Host'], 'panel.local:8080')
            self.assertEqual(call.kwargs['headers']['X-Test'], 'value')
            self.assertIs(call.kwargs['data'], data)

    @patch('requests.Session.request')
    def test_expiry_finds_new_address(self, request):
        self.session.get('http://panel.local/api/config/gui/')
        self.clock.return_value = 400
        self.resolver.return_value = address('192.0.2.11')
        self.session.get('http://panel.local/api/config/gui/')
        self.assertEqual(request.call_args.args[1], 'http://192.0.2.11/api/config/gui/')
        self.assertEqual(self.resolver.call_count, 2)

    @patch('requests.Session.request')
    def test_failed_upload_is_not_replayed_and_next_attempt_resolves_again(self, request):
        request.side_effect = requests.ConnectionError()
        with self.assertRaises(requests.ConnectionError):
            self.session.post('http://panel.local/sd/file', files={'file': ('image.tmp', b'image')})
        self.assertEqual(request.call_count, 1)
        request.side_effect = None
        self.resolver.return_value = address('192.0.2.11')
        self.session.get('http://panel.local/sd/status')
        self.assertEqual(request.call_args.args[1], 'http://192.0.2.11/sd/status')
        self.assertEqual(self.resolver.call_count, 2)

    @patch('requests.Session.request')
    def test_timeout_invalidates_address(self, request):
        request.side_effect = requests.ReadTimeout()
        with self.assertRaises(requests.ReadTimeout):
            self.session.get('http://panel.local/sd/status')
        self.assertFalse(self.cache.entries)

    @patch('requests.Session.request')
    def test_https_and_literal_addresses_keep_original_transport(self, request):
        for url in ('https://panel.local/sd/status', 'http://192.0.2.10/sd/status', 'http://[::1]/sd/status'):
            self.session.get(url)
            self.assertEqual(request.call_args.args[1], url)
        self.resolver.assert_not_called()

    @patch('requests.Session.request')
    def test_multiple_panels_have_independent_cache_entries(self, request):
        self.session.get('http://first.local/sd/status')
        self.session.get('http://second.local/sd/status')
        self.session.get('http://first.local/sd/status')
        self.assertEqual(self.resolver.call_count, 2)

    @patch('requests.Session.request')
    def test_resolution_failure_does_not_send_or_cache_request(self, request):
        self.resolver.side_effect = socket.gaierror()
        with self.assertRaises(requests.ConnectionError):
            self.session.get('http://panel.local/sd/status')
        request.assert_not_called()
        self.assertFalse(self.cache.entries)

    @patch('requests.Session.request')
    def test_ipv6_only_panel_falls_back_and_keeps_host(self, request):
        ipv6 = [(socket.AF_INET6, socket.SOCK_STREAM, 6, '', ('2001:db8::10', 8080, 0, 0))]
        self.resolver.side_effect = [socket.gaierror(), ipv6]
        self.session.get('http://panel.local:8080/sd/status')
        self.session.get('http://panel.local:8080/sd/status')
        self.assertEqual(self.resolver.call_args_list, [
            call('panel.local', 8080, family=socket.AF_INET, type=socket.SOCK_STREAM),
            call('panel.local', 8080, family=socket.AF_INET6, type=socket.SOCK_STREAM),
        ])
        self.assertEqual(request.call_args.args[1], 'http://[2001:db8::10]:8080/sd/status')
        self.assertEqual(request.call_args.kwargs['headers']['Host'], 'panel.local:8080')

    def test_empty_ipv4_result_also_falls_back(self):
        self.resolver.side_effect = [[], [(socket.AF_INET6, socket.SOCK_STREAM, 6, '', ('::1', 80, 0, 0))]]
        self.assertEqual(self.cache.resolve('panel.local', 80), '::1')
        self.assertEqual(self.resolver.call_count, 2)

    def test_empty_results_are_not_cached(self):
        self.resolver.return_value = []
        with self.assertRaises(requests.ConnectionError):
            self.cache.resolve('panel.local', 80)
        self.assertEqual(self.resolver.call_count, 2)
        self.assertFalse(self.cache.entries)
