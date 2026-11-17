"""Thread-safe live media state shared with the authenticated web preview."""
from __future__ import annotations

import copy
import hashlib
import io
import threading
import time

from PIL import Image

from service.media import fit_artwork


class LiveState:
    def __init__(self):
        from service.watercan import WatercanState
        from service.operations import Operations
        self.operations = Operations()
        self.watercan = WatercanState()
        from service.weather import WeatherState
        self.weather = WeatherState()
        self.lock = threading.RLock()
        self.sources = []
        self.stale = True
        self.updated_at = 0
        self.artwork = {}
        self.artwork_versions = {}
        self.displays = {}

    def display_status(self, display_id, state):
        with self.lock:
            self.displays[display_id] = {"state": state, "updated_at": int(time.time())}

    def display_statuses(self):
        with self.lock:
            return copy.deepcopy(self.displays)

    def update(self, sources, stale=False):
        safe = []
        allowed = ("id", "label", "title", "subtitle", "media_type", "artist", "album", "year",
                   "series_title", "season", "episode", "episode_title", "overview", "genre",
                   "rating", "runtime", "position", "duration", "state", "source_name",
                   "artwork_provider", "tmdb_url", "artwork_public_url", "timing_operation",
                   "app_id", "app_name", "channel")
        for source in sources:
            safe.append({key: copy.deepcopy(source.get(key)) for key in allowed if source.get(key) is not None})
        active_ids = {source["id"] for source in safe}
        with self.lock:
            self.sources = safe
            self.stale = bool(stale)
            self.updated_at = int(time.time())
            self.artwork = {key: value for key, value in self.artwork.items() if key in active_ids}
            self.artwork_versions = {key: value for key, value in self.artwork_versions.items() if key in active_ids}

    def set_stale(self, stale=True):
        with self.lock:
            self.stale = bool(stale)
            self.updated_at = int(time.time())

    def put_artwork(self, source_id, image):
        image.load()
        if image.width * image.height > 20_000_000:
            image.thumbnail((4096, 4096), Image.Resampling.LANCZOS)
        output = io.BytesIO()
        image.convert("RGB").save(output, format="PNG", optimize=True)
        data = output.getvalue()
        if len(data) > 16 * 1024 * 1024:
            raise ValueError("Artwork is too large")
        with self.lock:
            digest = hashlib.sha256(data).hexdigest()[:16]
            if self.artwork_versions.get(source_id) != digest:
                self.artwork[source_id] = data
                self.artwork_versions[source_id] = digest

    def snapshot(self):
        with self.lock:
            sources = copy.deepcopy(self.sources)
            for source in sources:
                source["artwork_version"] = self.artwork_versions.get(source["id"])
            return {"sources": sources, "stale": self.stale,
                    "updated_at": self.updated_at}

    def image(self, source_id, size=None):
        with self.lock:
            data = self.artwork.get(source_id)
        if not data:
            return None
        if not size:
            return data
        with Image.open(io.BytesIO(data)) as image:
            output = io.BytesIO()
            fit_artwork(image, size).save(output, format="PNG", optimize=True)
            return output.getvalue()
