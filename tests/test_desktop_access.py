import unittest

from service.display_access import LaunchCodes


class DesktopLaunchCodeTests(unittest.TestCase):
    def test_single_use_expiry_and_bounded_storage(self):
        now = [10]
        codes = LaunchCodes(clock=lambda: now[0])
        display = {'id': 'screen', 'web_token': 'test-only-display-token'}
        token = codes.issue(display)
        self.assertEqual(codes.consume(token), ('screen', 'test-only-display-token'))
        self.assertIsNone(codes.consume(token))
        token = codes.issue(display)
        now[0] = 70
        self.assertIsNone(codes.consume(token))
        for _ in range(200):
            codes.issue(display)
        self.assertLessEqual(len(codes.codes), 128)
        self.assertIsNone(codes.consume('untrusted'))
