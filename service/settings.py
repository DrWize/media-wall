"""Persistent configuration, administrator credentials and web sessions."""
from __future__ import annotations

from service.orientation import ORIENTATION_NAMES, add_inverted_profiles

import copy
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

import yaml


PBKDF2_ROUNDS = 600_000
ENTITY_RE = re.compile(r"^[a-z0-9_]+\.[a-z0-9_]+$")
NODE_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def display_feature_enabled(display, feature):
    """Configured extras are enabled by default for legacy displays."""
    if not display:
        return False
    if feature == 'plants':
        return 'watercan' in display.get('modules', []) and display.get('plants_enabled', True)
    if feature == 'weather':
        return bool(display.get('idle_weather_entity')) and display.get('weather_enabled', True)
    raise ValueError('Unknown display feature')


def _hash_secret(value: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", value.encode("utf-8"), salt, PBKDF2_ROUNDS)
    return f"pbkdf2_sha256${PBKDF2_ROUNDS}${salt.hex()}${digest.hex()}"


def _verify_secret(value: str, encoded: str) -> bool:
    try:
        algorithm, rounds, salt_hex, digest_hex = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        digest = hashlib.pbkdf2_hmac("sha256", value.encode("utf-8"), bytes.fromhex(salt_hex), int(rounds))
        return hmac.compare_digest(digest.hex(), digest_hex)
    except (ValueError, TypeError):
        return False


def _valid_http_url(value: str, label: str) -> str:
    value = str(value or "").strip().rstrip("/")
    parsed = urlparse(value)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError(f"{label} must be an http:// or https:// URL")
    return value


def migrate_source_pairs(settings):
    """Upgrade legacy players, preserving each player's artwork preferences."""
    result = copy.deepcopy(settings)
    sources = result.get("media", {}).get("sources", [])
    if not isinstance(sources, list):
        raise ValueError("Media sources must be a list")
    for source in sources:
        if not isinstance(source, dict):
            raise ValueError("Each media source must be an object")
        if "entity" in source:
            slot = "music" if source.get("kind") == "sonos" else "video"
            source[slot] = {key: source.pop(key) for key in
                            ("entity", "kind", "artwork", "artwork_priority", "music_artwork_priority", "plex_client_id")
                            if key in source}
    if settings.get("schema", 1) < 2:
        music = next((s for s in sources if s.get("id") == "sonos-arc"), None)
        video = next((s for s in sources if s.get("id") == "apple-tv"), None)
        if music and video and music.get("music") and video.get("video"):
            music.update(id="living-room", label="Living room", video=video["video"])
            sources.remove(video)
        for display in result.get("displays", []):
            if display.get("name") == "portrait-panel":
                display["name"] = "Living room display"
    return result


def check_fields(value, allowed, section):
    if not isinstance(value, dict):
        raise ValueError(f'{section} must be an object')
    if set(value) - allowed:
        # Field names and values may contain secrets; do not echo supplied data.
        raise ValueError(f'Unsupported field in {section}')


def validate_settings(settings: dict) -> dict:
    """Validate and normalize the complete persisted settings document."""
    result = migrate_source_pairs(settings)
    result.setdefault('installation_id', secrets.token_hex(16))
    if not re.fullmatch(r'[a-f0-9]{32}', str(result['installation_id'])):
        raise ValueError('Invalid installation identity')
    connections = result.setdefault("connections", {})
    ha = connections.setdefault("home_assistant", {})
    mqtt = connections.setdefault("mqtt", {})
    plex = connections.setdefault("plex", {})
    tmdb = connections.setdefault("tmdb", {})
    ha["url"] = _valid_http_url(ha["url"], "Home Assistant URL") if ha.get("url") else ""
    mqtt["host"] = str(mqtt.get("host", "")).strip()
    mqtt.setdefault('client_id', 'media-wall-' + secrets.token_hex(8))
    needs_mqtt = any(display.get("type", "esp32") == "esp32" for display in result.get("displays", []))
    if needs_mqtt and not mqtt["host"]:
        raise ValueError("MQTT host is required")
    try:
        mqtt["port"] = int(mqtt.get("port", 1883))
    except (TypeError, ValueError) as error:
        raise ValueError("MQTT port must be a number") from error
    if not 1 <= mqtt["port"] <= 65535:
        raise ValueError("MQTT port must be between 1 and 65535")
    if not NODE_RE.fullmatch(str(mqtt['client_id'])):
        raise ValueError('Invalid MQTT client identity')
    if plex.get("server_url"):
        plex["server_url"] = _valid_http_url(plex["server_url"], "Plex server URL")
    if not plex.get("client_id"):
        plex["client_id"] = secrets.token_hex(16)
    tmdb.setdefault("token", "")

    media = result.setdefault("media", {})
    sources = media.setdefault("sources", [])
    if not isinstance(sources, list) or (not sources and result.get("displays")):
        raise ValueError("Displays require at least one media source")
    seen = set()
    for source in sources:
        source["id"] = str(source.get("id", "")).strip()
        if not NODE_RE.fullmatch(source["id"]) or source["id"] in seen:
            raise ValueError("Each media source needs a unique simple ID")
        seen.add(source["id"])
        source["label"] = str(source.get("label") or source["id"]).strip()
        if not source.get("music") and not source.get("video"):
            raise ValueError("Each source needs a music or video player")
        for slot in ("music", "video"):
            player = source.get(slot)
            if not player:
                source[slot] = None
                continue
            if not isinstance(player, dict) or not ENTITY_RE.fullmatch(str(player.get("entity", ""))):
                raise ValueError(f"Invalid Home Assistant {slot} entity for {source['id']}")
            if not player["entity"].startswith("media_player."):
                raise ValueError("Sources must use Home Assistant media players")
            if 'suppress_tv_audio' in player and not isinstance(player['suppress_tv_audio'], bool):
                raise ValueError('TV audio association must be a boolean')
            player.setdefault("artwork", "entity_picture")
            if 'plex_client_id' in player:
                client_id = player['plex_client_id']
                if not isinstance(client_id, str) or len(client_id) > 256 or any(ord(c) < 32 for c in client_id):
                    raise ValueError('Plex client identifier must be text of at most 256 characters')
                player['plex_client_id'] = client_id.strip()
                if slot != 'video' and player['plex_client_id']:
                    raise ValueError('Plex playback fallback requires a video player')
            priority = player.setdefault("artwork_priority", "tmdb_first")
            if priority not in ("tmdb_first", "plex_first"):
                raise ValueError(f"Invalid artwork priority for {source['id']}")
            music_priority = player.setdefault("music_artwork_priority", "album_first")
            if music_priority not in ("album_first", "track_first"):
                raise ValueError(f"Invalid music artwork priority for {source['id']}")

    displays = result.setdefault("displays", [])
    if not isinstance(displays, list):
        raise ValueError("Displays must be a list")
    display_names, display_ids, display_nodes, display_urls = set(), set(), set(), set()
    for display in displays:
        display["name"] = str(display.get("name", "")).strip()
        display.setdefault("id", secrets.token_hex(8))
        display.setdefault("type", "esp32")
        if display.get("preferred_orientation") not in (None, *ORIENTATION_NAMES):
            raise ValueError("Display orientation must be portrait, landscape, an inverted orientation or keep current")
        if display["type"] not in ("esp32", "web"):
            raise ValueError("Display type must be esp32 or web")
        if 'follow_room' in display and not isinstance(display['follow_room'], bool):
            raise ValueError('Follow room must be a boolean')
        for timezone_field in ('clock_timezone', 'weather_timezone'):
            if display.get(timezone_field):
                from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
                try:
                    ZoneInfo(display[timezone_field])
                except (ZoneInfoNotFoundError, ValueError, TypeError):
                    raise ValueError('Invalid display timezone') from None
        if not display["name"] or not NODE_RE.fullmatch(str(display["id"])):
            raise ValueError("Each display needs a name and a stable ID")
        for key, used in (("name", display_names), ("id", display_ids)):
            if display[key] in used:
                raise ValueError(f"Each display needs a unique {key}")
            used.add(display[key])
        display["node"] = str(display.get("node", "")).strip()
        if display["type"] == "esp32":
            if not NODE_RE.fullmatch(display["node"]):
                raise ValueError("Each ESP32 display needs a simple MQTT node")
            display["url"] = _valid_http_url(display.get("url", ""), f"URL for {display['name']}")
            for key, used in (("node", display_nodes), ("url", display_urls)):
                if display[key] in used:
                    raise ValueError(f"Each ESP32 display needs a unique {key}")
                used.add(display[key])
        display.setdefault("web_token", secrets.token_urlsafe(32))
        if not isinstance(display["web_token"], str) or len(display["web_token"]) < 32:
            raise ValueError("Invalid display link")
        if display.get('follow_room'):
            display['source_ids'] = [s['id'] for s in sources if s.get('home_id') == display.get('home_id') and s.get('room_id', '') == display.get('room_id', '')]
        assigned = display.setdefault("source_ids", None)
        if assigned is not None and (not isinstance(assigned, list) or not assigned
                or any(not isinstance(item, str) or item not in seen for item in assigned)
                or len(set(assigned)) != len(assigned)):
            raise ValueError("Display source_ids must be null (all sources) or a nonempty list of unique existing source IDs")
        if 'media_selections' in display:
            selections = display['media_selections']
            check_fields(selections, {'video', 'music'}, 'screen media selections')
            for slot in ('video', 'music'):
                values = selections.get(slot)
                if not isinstance(values, list) or any(not isinstance(i, str) for i in values) or len(set(values)) != len(values):
                    raise ValueError('Invalid screen media selections')
            # Source membership can change through room-following or legacy Admin.
            selected = assigned if assigned is not None else [s['id'] for s in sources]
            for slot in ('video', 'music'):
                selections[slot] = [i for i in selections[slot] if i in selected]
            categorized = set(selections['video'] + selections['music'])
            for source in sources:
                if source['id'] in selected and source['id'] not in categorized:
                    selections['music' if source.get('music') and not source.get('video') else 'video'].append(source['id'])
        display.setdefault("modules", ["media"])
        modules = display["modules"]
        if not isinstance(modules, list) or 'media' not in modules or any(m not in ('media', 'watercan') for m in modules) or len(set(modules)) != len(modules):
            raise ValueError('Display modules must contain media and optionally watercan')
        for enabled_field in ('plants_enabled', 'weather_enabled'):
            if enabled_field in display and not isinstance(display[enabled_field], bool):
                raise ValueError(enabled_field + ' must be a boolean')
        weather = display.get('idle_weather_entity', '')
        if not isinstance(weather, str) or (weather and (not ENTITY_RE.fullmatch(weather) or not weather.startswith('weather.'))):
            raise ValueError('Idle weather must use a Home Assistant weather entity')
        location = display.setdefault('weather_location_name', '')
        if not isinstance(location, str) or len(location.strip()) > 60:
            raise ValueError('Weather location name must be at most 60 characters')
        display['weather_location_name'] = location.strip()
        display.setdefault("transition", {"mode": "black_swap", "cover_ms": 100, "settle_ms": 850})
        profiles = display.setdefault("orientations", {})
        defaults = {"portrait": {"rotate": 1, "width": 480, "height": 800},
                    "landscape": {"rotate": 0, "width": 800, "height": 480}}
        for name, default in defaults.items():
            profile = profiles.setdefault(name, default)
            if not {"rotate", "width", "height"} <= profile.keys():
                raise ValueError(f"{display['name']} {name} profile is incomplete")

        add_inverted_profiles(profiles)

    service = result.setdefault("service", {})
    for key, default, low, high in (
        ("poll_seconds", 3, 1, 300), ("source_rotation_seconds", 15, 3, 3600),
        ("overlay_seconds", 10, 3, 300), ("stale_data_seconds", 20, 5, 3600),
        ("watercan_display_seconds", 30, 5, 3600), ("weather_display_seconds", 30, 5, 3600)):
        try:
            service[key] = int(service.get(key, default))
        except (TypeError, ValueError) as error:
            raise ValueError(f"{key} must be a number") from error
        if not low <= service[key] <= high:
            raise ValueError(f"{key} is outside its supported range")
    plants = result.setdefault('plants', {})
    if not isinstance(plants, dict):
        raise ValueError('Plant preferences must be an object')
    for key, default, low, high in (('poll_seconds', 300, 10, 86400),
                                   ('stale_seconds', 600, 11, 172800),
                                   ('retry_seconds', 10, 1, 300)):
        value = plants.setdefault(key, default)
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            raise ValueError(f'plants.{key} must be an integer between {low} and {high}')
    if plants['stale_seconds'] <= plants['poll_seconds']:
        raise ValueError('plants.stale_seconds must exceed plants.poll_seconds')
    menu = result.setdefault('display_menu', {})
    if not isinstance(menu, dict):
        raise ValueError('Display menu preferences must be an object')
    menu.setdefault('interaction', 'tap_info')
    menu.setdefault('gear_visibility', 'on_tap')
    if menu['interaction'] not in ('tap_info', 'tap_menu'):
        raise ValueError('Display menu interaction must be tap_info or tap_menu')
    if menu['gear_visibility'] not in ('on_tap', 'always'):
        raise ValueError('Gear visibility must be on_tap or always')
    weather = result.setdefault('weather', {})
    if not isinstance(weather, dict):
        raise ValueError('Weather preferences must be an object')
    weather.setdefault('language', 'sv')
    weather.setdefault('clock_format', '24h')
    if weather['language'] not in ('sv', 'en') or weather['clock_format'] not in ('12h', '24h'):
        raise ValueError('Weather language must be sv/en and clock format 12h/24h')
    result["schema"] = 2
    return result


def default_settings() -> dict:
    return {
        "schema": 2,
        "admin": None,
        "connections": {
            "home_assistant": {"url": "", "token": ""},
            "mqtt": {"host": "", "port": 1883, "username": "", "password": ""},
            "plex": {"server_url": "", "token": "", "client_id": secrets.token_hex(16)},
            "tmdb": {"token": ""},
        },
        "service": {"poll_seconds": 3, "source_rotation_seconds": 15,
                    "overlay_seconds": 10, "stale_data_seconds": 20,
                    "watercan_display_seconds": 30, "weather_display_seconds": 30},
        "media": {"sources": []},
        "displays": [],
    }


class SettingsStore:
    def __init__(self, data_root, config_path=None, environ=None):
        self.root = Path(data_root)
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "settings.json"
        self.pending_setup_path = self.root / "pending-setup-code"
        self.backup_dir = self.root / "backups"
        self.backup_dir.mkdir(exist_ok=True)
        self.lock = threading.RLock()
        self.environ = os.environ if environ is None else environ
        if self.path.exists():
            self._settings = json.loads(self.path.read_text(encoding="utf-8"))
            normalized = validate_settings(self._settings)
            if normalized != self._settings:
                self.save(normalized)
        else:
            self._settings = self._migrate(config_path)
            self._write(self._settings)

    def _migrate(self, config_path):
        settings = default_settings()
        path = Path(config_path) if config_path else None
        if path and path.exists():
            legacy = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
            stamp = time.strftime("%Y%m%d-%H%M%S")
            shutil.copyfile(path, self.backup_dir / f"legacy-config-{stamp}.yaml")
            ha = legacy.get("home_assistant", {})
            mq = legacy.get("mqtt", {})
            settings["connections"]["home_assistant"].update(
                url=ha.get("url", settings["connections"]["home_assistant"]["url"]),
                token=self.environ.get(ha.get("token_env", ""), ""))
            settings["connections"]["mqtt"].update(
                host=mq.get("host", settings["connections"]["mqtt"]["host"]),
                port=mq.get("port", 1883),
                username=self.environ.get(mq.get("username_env", ""), ""),
                password=self.environ.get(mq.get("password_env", ""), ""))
            for key in settings["service"]:
                if key in legacy:
                    settings["service"][key] = legacy[key]
            if legacy.get("media", {}).get("sources"):
                settings["media"] = copy.deepcopy(legacy["media"])
            if legacy.get("displays"):
                settings["displays"] = copy.deepcopy(legacy["displays"])
            migration = {"source": str(path), "imported_at": int(time.time()),
                         "credential_environment": {
                             "home_assistant": bool(settings["connections"]["home_assistant"]["token"]),
                             "mqtt_username": bool(settings["connections"]["mqtt"]["username"]),
                             "mqtt_password": bool(settings["connections"]["mqtt"]["password"])}}
            (self.backup_dir / f"migration-{stamp}.json").write_text(
                json.dumps(migration, indent=2), encoding="utf-8")
        return validate_settings(settings)

    def _write(self, settings):
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
        try:
            os.chmod(temporary, 0o600)
        except OSError:
            pass
        os.replace(temporary, self.path)

    def snapshot(self):
        with self.lock:
            return copy.deepcopy(self._settings)

    def save(self, settings):
        normalized = validate_settings(settings)
        with self.lock:
            if self.path.exists():
                stamp = time.strftime("%Y%m%d-%H%M%S") + f"-{time.time_ns() % 1_000_000:06d}"
                shutil.copyfile(self.path, self.backup_dir / f"settings-{stamp}.json")
            self._write(normalized)
            self._settings = normalized
        return self.snapshot()

    def effective_config(self):
        value = self.snapshot()
        connections = value["connections"]
        config = copy.deepcopy(value["service"])
        config.update({
            "home_assistant": copy.deepcopy(connections["home_assistant"]),
            "mqtt": copy.deepcopy(connections["mqtt"]),
            "providers": {"plex": copy.deepcopy(connections["plex"]),
                          "tmdb": copy.deepcopy(connections["tmdb"])},
            "media": copy.deepcopy(value["media"]),
            "displays": copy.deepcopy(value["displays"]),
            "weather": copy.deepcopy(value['weather']),
            "display_menu": copy.deepcopy(value['display_menu']),
        })
        return config

    def public(self):
        value = self.snapshot()
        connections = value["connections"]
        return {
            "username": (value.get("admin") or {}).get("username", ""),
            "weather": copy.deepcopy(value['weather']),
            "service": copy.deepcopy(value['service']),
            "plants": copy.deepcopy(value['plants']),
            "display_menu": copy.deepcopy(value['display_menu']),
            "connections": {
                "home_assistant": {"url": connections["home_assistant"].get("url", ""),
                                   "token_configured": bool(connections["home_assistant"].get("token"))},
                "mqtt": {"host": connections["mqtt"].get("host", ""),
                         "port": connections["mqtt"].get("port", 1883),
                         "username": connections["mqtt"].get("username", ""),
                         "password_configured": bool(connections["mqtt"].get("password"))},
                "plex": {"server_url": connections["plex"].get("server_url", ""),
                         "token_configured": bool(connections["plex"].get("token"))},
                "tmdb": {"token_configured": bool(connections["tmdb"].get("token"))},
            },
            "source": copy.deepcopy(value["media"]["sources"][0]) if value["media"]["sources"] else None,
            "sources": copy.deepcopy(value["media"]["sources"]),
            "display": self._public_display(value["displays"][0]) if value["displays"] else None,
            "displays": [self._public_display(display) for display in value["displays"]],
        }

    @staticmethod
    def _public_display(display):
        return {key: copy.deepcopy(value) for key, value in display.items() if key != "web_token"}

    def candidate_from_public(self, payload):
        check_fields(payload, {'connections', 'sources', 'source', 'source_id', 'displays',
                               'display', 'weather', 'service', 'plants', 'display_menu'}, 'settings')
        candidate = self.snapshot()
        for section, allowed in (
            ('service', {'poll_seconds', 'source_rotation_seconds', 'overlay_seconds', 'stale_data_seconds',
                         'watercan_display_seconds', 'weather_display_seconds'}),
            ('plants', {'poll_seconds', 'stale_seconds', 'retry_seconds'}),
            ('display_menu', {'interaction', 'gear_visibility'})):
            if section in payload:
                check_fields(payload[section], allowed, section)
                if section == 'service' and any(isinstance(v, bool) or not isinstance(v, int) for v in payload[section].values()):
                    raise ValueError('Service timings must be integers')
                candidate[section].update(payload[section])
        if 'weather' in payload:
            if not isinstance(payload['weather'], dict) or not set(payload['weather']) <= {'language', 'clock_format'}:
                raise ValueError('Invalid weather preferences')
            candidate['weather'].update(payload['weather'])
        connections = candidate["connections"]
        incoming = payload.get("connections", {})
        check_fields(incoming, {'home_assistant', 'mqtt', 'plex', 'tmdb'}, 'connections')
        for name, allowed in (
            ('home_assistant', {'url', 'token', 'token_configured'}),
            ('mqtt', {'host', 'port', 'username', 'password', 'password_configured'}),
            ('plex', {'server_url', 'token', 'token_configured', 'client_id'}),
            ('tmdb', {'token', 'token_configured'})):
            if name in incoming:
                check_fields(incoming[name], allowed, 'connections.' + name)
        for name in ("home_assistant", "mqtt", "plex"):
            for key, value in incoming.get(name, {}).items():
                if key not in ("token", "password", "token_configured", "password_configured") and value is not None:
                    connections[name][key] = value
        if "token" in incoming.get("tmdb", {}) and incoming["tmdb"]["token"]:
            connections["tmdb"]["token"] = incoming["tmdb"]["token"]
        if "token" in incoming.get("home_assistant", {}) and incoming["home_assistant"]["token"]:
            connections["home_assistant"]["token"] = incoming["home_assistant"]["token"]
        if "password" in incoming.get("mqtt", {}) and incoming["mqtt"]["password"]:
            connections["mqtt"]["password"] = incoming["mqtt"]["password"]
        if "token" in incoming.get("plex", {}) and incoming["plex"]["token"]:
            connections["plex"]["token"] = incoming["plex"]["token"]
        if "sources" in payload:
            if not isinstance(payload['sources'], list):
                raise ValueError('Sources must be a list')
            for source in payload['sources']:
                self._check_source(source)
            candidate["media"]["sources"] = copy.deepcopy(payload["sources"])
        if payload.get("source"):
            self._check_source(payload['source'])
            source_id = payload.get("source_id", candidate["media"]["sources"][0]["id"])
            source = next((item for item in candidate["media"]["sources"] if item["id"] == source_id), None)
            if source is None:
                raise ValueError("Unknown media source")
            incoming_source = copy.deepcopy(payload["source"])
            slot = "music" if source.get("music") and not source.get("video") else "video"
            player_changes = {key: incoming_source.pop(key) for key in
                              ("entity", "kind", "artwork", "artwork_priority", "music_artwork_priority", "plex_client_id")
                              if key in incoming_source}
            if player_changes:
                source.setdefault(slot, {})
                source[slot] = {**(source.get(slot) or {}), **player_changes}
            source.update(incoming_source)
        if "displays" in payload:
            if not isinstance(payload['displays'], list):
                raise ValueError('Displays must be a list')
            for display in payload['displays']:
                check_fields(display, {'id', 'name', 'type', 'node', 'url', 'source_ids',
                                      'preferred_orientation', 'modules', 'plants_enabled', 'weather_enabled', 'idle_weather_entity',
                                      'weather_location_name', 'orientations', 'transition',
                                      'home_id', 'room_id', 'follow_room', 'target', 'clock_timezone', 'weather_timezone', 'media_selections'}, 'display')
            previous = {display.get("id"): display for display in candidate["displays"]}
            candidate["displays"] = copy.deepcopy(payload["displays"])
            for display in candidate["displays"]:
                old = previous.get(display.get("id"))
                if old and old.get("type", "esp32") != display.get("type", "esp32"):
                    raise ValueError("Add a new screen to change display type")
                if old:
                    display["web_token"] = old["web_token"]
        if payload.get("display"):
            check_fields(payload['display'], {'name', 'node', 'url', 'source_ids', 'type',
                         'preferred_orientation', 'modules', 'plants_enabled', 'weather_enabled', 'idle_weather_entity', 'weather_location_name'}, 'display')
            for key in ("name", "node", "url", "source_ids", "type", "preferred_orientation", "modules", "plants_enabled", "weather_enabled", "idle_weather_entity", "weather_location_name"):
                if key in payload["display"]:
                    candidate["displays"][0][key] = payload["display"][key]
            if candidate['displays'][0].get('type', 'esp32') != self.snapshot()['displays'][0].get('type', 'esp32'):
                raise ValueError("Add a new screen to change display type")
        return validate_settings(candidate)

    def update_from_public(self, payload):
        return self.save(self.candidate_from_public(payload))

    @staticmethod
    def _check_source(source):
        player_fields = {'entity', 'kind', 'artwork', 'artwork_priority', 'music_artwork_priority', 'plex_client_id', 'suppress_tv_audio'}
        check_fields(source, {'id', 'label', 'music', 'video', 'home_id', 'room_id'} | player_fields, 'source')
        for slot in ('music', 'video'):
            if source.get(slot) is not None:
                check_fields(source[slot], player_fields, 'source.' + slot)

    def remember_panel_orientation(self, display_id, orientation):
        with self.lock:
            candidate = self.snapshot()
            display = next((item for item in candidate['displays'] if item['id'] == display_id), None)
            if display and display['type'] == 'esp32':
                display['preferred_orientation'] = orientation
                self.save(candidate)

    def rotate_web_token(self, display_id):
        candidate = self.snapshot()
        display = next((item for item in candidate["displays"] if item.get("id") == display_id), None)
        if display is None:
            raise ValueError("Unknown display")
        display["web_token"] = secrets.token_urlsafe(32)
        self.save(candidate)
        return display["web_token"]

    def setup_required(self):
        return not bool(self.snapshot().get("admin"))

    def create_admin(self, username, password):
        if not isinstance(username, str):
            raise ValueError('Enter a username')
        username = str(username or "").strip()
        if len(username) < 3 or not isinstance(password, str) or len(password) < 10:
            raise ValueError("Use a username of at least 3 characters and a password of at least 10 characters")
        with self.lock:
            if not self.setup_required():
                raise ValueError("An administrator already exists. Sign in instead.")
            candidate = self.snapshot()
            candidate["admin"] = {"username": username, "password_hash": _hash_secret(password)}
            if 'onboarding' not in candidate:
                from service.onboarding import progress
                candidate['onboarding'] = progress(candidate)
            candidate.pop("setup_code_hash", None)  # Discard obsolete bootstrap state on migration.
            self.save(candidate)
            self.pending_setup_path.unlink(missing_ok=True)

    def verify_admin(self, username, password):
        admin = self.snapshot().get("admin") or {}
        return hmac.compare_digest(str(username or ""), str(admin.get("username", ""))) and _verify_secret(password or "", admin.get("password_hash", ""))

    def change_password(self, current, new_password):
        value = self.snapshot()
        admin = value.get("admin") or {}
        if not _verify_secret(current or "", admin.get("password_hash", "")):
            raise ValueError("Current password is incorrect")
        if len(new_password or "") < 10:
            raise ValueError("The new password must be at least 10 characters")
        admin["password_hash"] = _hash_secret(new_password)
        self.save(value)

    def reset_admin(self):
        with self.lock:
            value = self.snapshot()
            value["admin"] = None
            value.pop("setup_code_hash", None)
            self.save(value)
            self.pending_setup_path.unlink(missing_ok=True)
            SessionManager(data_root=self.root).destroy_all()


SESSION_LIFETIME = 30 * 24 * 60 * 60


class SessionManager:
    def __init__(self, lifetime=SESSION_LIFETIME, data_root=None, admin=None):
        self.lifetime = lifetime
        self.sessions = {}
        self.lock = threading.Lock()
        self.path = Path(data_root) / 'sessions.json' if data_root is not None else None
        self.admin = admin
        if self.path and self.path.exists():
            try:
                saved = json.loads(self.path.read_text(encoding='utf-8'))
                if saved.get('schema') != 1 or not isinstance(saved.get('sessions'), dict):
                    raise ValueError('Invalid session store')
                for key, session in saved['sessions'].items():
                    if (not re.fullmatch(r'[0-9a-f]{64}', key) or not isinstance(session, dict)
                            or not isinstance(session.get('username'), str)
                            or not isinstance(session.get('csrf'), str)
                            or not isinstance(session.get('identity'), str)
                            or not isinstance(session.get('expires'), (int, float))
                            or not math.isfinite(session['expires'])):
                        raise ValueError('Invalid session store')
                self.sessions = saved['sessions']
            except (OSError, ValueError, AttributeError, TypeError):
                self.sessions = {}  # Corrupt storage must never grant access.

    def _identity(self):
        # Password change or offline account reset invalidates saved sessions.
        admin = self.admin() if self.admin else None
        return hashlib.sha256(json.dumps(admin, sort_keys=True).encode()).hexdigest()

    @staticmethod
    def _key(session_id):
        return hashlib.sha256(session_id.encode()).hexdigest()

    def _save(self):
        if self.path is None:
            return
        temporary = self.path.with_suffix('.tmp')
        # Restrict permissions before writing any session data.
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            os.chmod(temporary, 0o600)
            with os.fdopen(fd, 'w', encoding='utf-8') as output:
                fd = None
                json.dump({'schema': 1, 'sessions': self.sessions}, output)
                output.flush()
                os.fsync(output.fileno())
            os.replace(temporary, self.path)
        finally:
            if fd is not None:
                os.close(fd)
            temporary.unlink(missing_ok=True)

    def create(self, username):
        session_id, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        with self.lock:
            now, identity = time.time(), self._identity()
            self.sessions = {key: value for key, value in self.sessions.items()
                             if value['expires'] > now and value['identity'] == identity}
            # Bound storage even if a client repeatedly signs in.
            while len(self.sessions) >= 100:
                self.sessions.pop(min(self.sessions, key=lambda key: self.sessions[key]['expires']))
            self.sessions[self._key(session_id)] = {"username": username, "csrf": csrf,
                                                    "identity": identity, "expires": now + self.lifetime}
            self._save()
        return session_id, csrf

    def get(self, session_id):
        with self.lock:
            key = self._key(session_id)
            session = self.sessions.get(key)
            if not session:
                return None
            if session['expires'] <= time.time() or session['identity'] != self._identity():
                self.sessions.pop(key, None)
                self._save()
                return None
            return copy.deepcopy(session)

    def destroy(self, session_id):
        with self.lock:
            self.sessions.pop(self._key(session_id), None)
            self._save()

    def destroy_all(self):
        with self.lock:
            self.sessions.clear()
            self._save()
