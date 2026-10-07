"""Short-lived, one-use handoff to a display-only desktop window."""
import secrets
import threading
import time


class LaunchCodes:
    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.codes = {}

    def issue(self, display):
        with self.lock:
            now = self.clock()
            self.codes = {key: value for key, value in self.codes.items() if value[0] > now}
            while len(self.codes) >= 128:
                self.codes.pop(next(iter(self.codes)))
            code = secrets.token_urlsafe(32)
            self.codes[code] = (now + 60, display['id'], display['web_token'])
            return code

    def consume(self, code):
        with self.lock:
            value = self.codes.pop(code, None)
            return value[1:] if value and value[0] > self.clock() else None
