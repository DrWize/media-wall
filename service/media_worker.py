"""Fetch complete media snapshots without blocking display controls."""
import queue
import threading
import time

import requests


class MediaWorker:
    def __init__(self, poll, interval):
        self.poll = poll
        self.interval = interval
        self.stop = threading.Event()
        self.results = queue.Queue(maxsize=1)
        self.thread = threading.Thread(target=self._run, daemon=True, name='media-artwork')

    def start(self):
        self.thread.start()

    def _run(self):
        while not self.stop.is_set():
            try:
                sources = self.poll(self.stop)
                result = (time.monotonic(), sources)
            except (requests.RequestException, OSError, ValueError):
                result = None  # Keep the last complete snapshot on any failed poll.
            if result is not None and not self.stop.is_set():
                try:
                    self.results.get_nowait()
                except queue.Empty:
                    pass
                self.results.put_nowait(result)
            self.stop.wait(self.interval)

    def latest(self):
        try:
            return self.results.get_nowait()
        except queue.Empty:
            return None

    def close(self):
        self.stop.set()
        # Finish the bounded in-flight HTTP work before a new worker can write
        # the same metadata cache. Discard its result after shutdown starts.
        self.thread.join()
