"""Optional Plex and TMDB metadata enrichment with conservative matching."""
from __future__ import annotations

import copy
from datetime import datetime, timezone
import json
import re
import threading
import time
import unicodedata
from pathlib import Path
from urllib.parse import quote

import requests


def normalized_title(value):
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode("ascii")
    text = re.sub(r"\s*\((?:19|20)\d{2}\)\s*$", "", text)
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).strip()


def normalize_prime_series(source):
    """Use Prime's explicit episode description when its series field is absent."""
    if source.get("series_title") or source.get("media_type") != "tv":
        return
    app = normalized_title(source.get("source_name"))
    if app not in ("prime video", "amazon prime video", "amazon video"):
        return
    description = unicodedata.normalize("NFC", str(source.get("artist") or ""))
    episode = re.match(r"^\s*(?:Säsong\s+\d+\s*,\s*avsnitt\s+\d+\b|"
                       r"Season\s+\d+\s*,\s*Episode\s+\d+\b)", description, re.IGNORECASE)
    title = str(source.get("title") or "").strip()
    if episode and title:
        source["series_title"] = title


def unique_tmdb_match(results, title, year=None, media_type=None):
    wanted = normalized_title(title)
    matches = []
    for result in results or []:
        kind = result.get("media_type") or media_type
        if media_type and kind and kind != media_type:
            continue
        candidate = result.get("title") or result.get("name")
        if normalized_title(candidate) != wanted:
            continue
        date = result.get("release_date") or result.get("first_air_date") or ""
        candidate_year = str(date)[:4] if date else str(result.get("year") or "")
        if year and str(year) != candidate_year:
            continue
        matches.append(result)
    return matches[0] if len(matches) == 1 else None


def plex_player_match(sessions, client_id):
    """Client identity is explicit; never infer it from title or room names."""
    if not client_id:
        return None
    matches = [item for item in sessions or []
               if item.get('Player', {}).get('machineIdentifier') == client_id]
    return matches[0] if len(matches) == 1 else None


def plex_session_match(sessions, source):
    client_id = source.get('plex_client_id')
    if client_id:
        item = plex_player_match(sessions, client_id)
        sessions = [item] if item else []
    wanted = {normalized_title(source.get("title")), normalized_title(source.get("series_title")),
              normalized_title(source.get("episode_title"))} - {""}
    matches = []
    for item in sessions or []:
        candidates = {normalized_title(item.get(key)) for key in
                      ("title", "grandparentTitle", "parentTitle")} - {""}
        if wanted & candidates:
            matches.append(item)
    return matches[0] if len(matches) == 1 else None


def _plex_metadata(item):
    kind = item.get("type")
    result = {}
    if kind in ("movie", "episode", "track"):
        result["media_type"] = {"movie": "movie", "episode": "tv", "track": "music"}[kind]
    mappings = {"summary": "overview", "year": "year", "rating": "rating",
                "duration": "duration", "viewOffset": "position", "grandparentTitle": "series_title",
                "parentIndex": "season", "index": "episode"}
    for source_key, target_key in mappings.items():
        if item.get(source_key) is not None:
            value = item[source_key]
            if source_key in ("duration", "viewOffset"):
                value = int(value) // 1000
            result[target_key] = value
    if kind == "episode" and item.get("title"):
        result["episode_title"] = item["title"]
    if kind in ("movie", "episode"):
        item_id = item.get("grandparentRatingKey") if kind == "episode" else item.get("ratingKey")
        if item_id:
            result["plex_item_id"] = str(item_id)
        poster = item.get("grandparentThumb") if kind == "episode" else item.get("thumb")
        if poster:
            result["plex_image"] = poster
    if kind == "track":
        item_id = item.get("parentRatingKey") or item.get("ratingKey")
        if item_id:
            result["plex_item_id"] = str(item_id)
        if item.get("parentThumb"):
            result["plex_album_image"] = item["parentThumb"]
        if item.get("thumb"):
            result["plex_track_image"] = item["thumb"]
    genres = item.get("Genre") or []
    if genres:
        result["genre"] = ", ".join(g.get("tag", "") for g in genres[:3] if g.get("tag"))
    guids = item.get("Guid") or []
    result["external_ids"] = [g.get("id") for g in guids if g.get("id")]
    return result


class MetadataEnricher:
    def __init__(self, providers, data_root, session=None):
        self.providers = providers or {}
        self.session = session or requests.Session()
        self.path = Path(data_root) / "metadata-cache.json"
        self.lock = threading.Lock()
        try:
            self.cache = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            self.cache = {}
        self.plex_sessions = (0, [])
        self.pause_path = Path(data_root) / 'plex-pause-state.json'
        try:
            saved = json.loads(self.pause_path.read_text(encoding='utf-8'))
            self.plex_pauses = {key: value for key, value in saved.items()
                                if isinstance(value, (int, float)) and not isinstance(value, bool)}
        except (OSError, ValueError, TypeError, AttributeError):
            self.plex_pauses = {}

    def _save_cache(self):
        temporary = self.path.with_suffix(".tmp")
        temporary.write_text(json.dumps(self.cache, ensure_ascii=False, indent=2), encoding="utf-8")
        temporary.replace(self.path)

    def _plex(self):
        config = self.providers.get("plex", {})
        if not config.get("server_url") or not config.get("token"):
            return []
        if time.monotonic() - self.plex_sessions[0] < 5:
            return self.plex_sessions[1]
        response = self.session.get(config["server_url"].rstrip("/") + "/status/sessions",
                                    headers={"X-Plex-Token": config["token"], "Accept": "application/json"},
                                    timeout=8)
        response.raise_for_status()
        sessions = response.json().get("MediaContainer", {}).get("Metadata", [])
        self.plex_sessions = (time.monotonic(), sessions)
        return sessions

    def playback(self, client_id):
        """Return a HA-shaped snapshot only for one explicitly mapped video client."""
        item = plex_player_match(self._plex(), client_id)
        if not item or item.get('type') not in ('movie', 'episode'):
            return None
        state = item.get('Player', {}).get('state')
        if state not in ('playing', 'paused'):
            return None
        # Persist pause onset across worker/service restarts. Only confirmed
        # playing clears it; changes to the title/session cannot reset expiry.
        changed = False
        if state == 'playing':
            changed = self.plex_pauses.pop(client_id, None) is not None
            since = time.time()
        else:
            since = self.plex_pauses.get(client_id)
            if since is None:
                since = self.plex_pauses[client_id] = time.time()
                changed = True
        if changed:
            temporary = self.pause_path.with_suffix('.tmp')
            temporary.write_text(json.dumps(self.plex_pauses), encoding='utf-8')
            temporary.replace(self.pause_path)
        details = _plex_metadata(item)
        stamp = time.time() - max(0, time.monotonic() - self.plex_sessions[0])
        attributes = {
            'media_title': item.get('title'), 'media_content_type': details.get('media_type'),
            'media_content_id': item.get('ratingKey'), 'media_series_title': details.get('series_title'),
            'media_season': details.get('season'), 'media_episode': details.get('episode'),
            'media_duration': details.get('duration'), 'media_position': details.get('position'),
            'media_position_updated_at': datetime.fromtimestamp(stamp, timezone.utc).isoformat(),
            'app_name': 'Plex', 'source': 'Plex',
        }
        return ({'state': state, 'last_changed': datetime.fromtimestamp(since, timezone.utc).isoformat(),
                 'attributes': attributes}, item)

    def _tmdb_details(self, source, external_ids):
        config = self.providers.get("tmdb", {})
        token = config.get("token")
        if not token:
            return {}
        headers = {"Authorization": "Bearer " + token, "Accept": "application/json"}
        media_type = source.get("media_type")
        match = None
        for external in external_ids:
            if external and external.startswith("imdb://"):
                response = self.session.get("https://api.themoviedb.org/3/find/" + quote(external[7:]),
                                            params={"external_source": "imdb_id"}, headers=headers, timeout=8)
                response.raise_for_status()
                data = response.json()
                candidates = data.get(f"{media_type}_results", []) if media_type in ("movie", "tv") else []
                if len(candidates) == 1:
                    match = candidates[0]
                    break
        if not match and media_type in ("movie", "tv"):
            query = source.get("series_title") if media_type == "tv" else source.get("title")
            if not query:
                return {}
            params = {"query": query, "include_adult": "false"}
            year = source.get("year")
            if year:
                params["year" if media_type == "movie" else "first_air_date_year"] = year
            response = self.session.get(f"https://api.themoviedb.org/3/search/{media_type}",
                                        params=params, headers=headers, timeout=8)
            response.raise_for_status()
            match = unique_tmdb_match(response.json().get("results", []), query, year, media_type)
        if not match:
            return {}
        response = self.session.get(f"https://api.themoviedb.org/3/{media_type}/{match['id']}",
                                    headers=headers, params={"language": "en-US"}, timeout=8)
        response.raise_for_status()
        details = response.json()
        result = {"overview": details.get("overview") or match.get("overview"),
                  "rating": details.get("vote_average"),
                  "runtime": details.get("runtime") or (details.get("episode_run_time") or [None])[0],
                  "genre": ", ".join(g["name"] for g in details.get("genres", [])[:3]),
                  "tmdb_id": match["id"],
                  "tmdb_url": f"https://www.themoviedb.org/{media_type}/{match['id']}"}
        poster_path = details.get("poster_path") or match.get("poster_path")
        if poster_path:
            result["tmdb_image"] = "https://image.tmdb.org/t/p/original" + poster_path
        date = details.get("release_date") or details.get("first_air_date") or ""
        if date:
            result["year"] = date[:4]
        return {key: value for key, value in result.items() if value not in (None, "", [])}

    def enrich(self, source, plex_item=None, plex_client_id=None):
        result = copy.deepcopy(source)
        normalize_prime_series(result)
        external_ids = []
        try:
            plex = plex_item if plex_item is not None else plex_session_match(
                self._plex(), {**source, 'plex_client_id': plex_client_id})
            if plex:
                details = _plex_metadata(plex)
                external_ids = details.pop("external_ids", [])
                result.update({key: value for key, value in details.items() if value not in (None, "")})
        except (requests.RequestException, ValueError, TypeError):
            pass
        cache_key = "v2|" + "|".join(str(result.get(key) or "") for key in
                                      ("media_type", "series_title", "title", "year"))
        # A service name is branding, not evidence of a programme identity.
        if (not external_ids and not result.get('series_title') and
                ' '.join(str(result.get('title', '')).split()).casefold() in ('tv4', 'tv4 play')):
            return result
        if result.get("media_type") not in ("movie", "tv") or not self.providers.get("tmdb", {}).get("token"):
            return result
        with self.lock:
            cached = self.cache.get(cache_key)
        if cached is None:
            try:
                cached = self._tmdb_details(result, external_ids)
            except (requests.RequestException, ValueError, TypeError, KeyError):
                cached = None
            if cached is not None:
                with self.lock:
                    self.cache[cache_key] = cached
                    try:
                        self._save_cache()
                    except OSError:
                        pass
        if cached is None:
            return result
        result.update({key: value for key, value in cached.items() if value not in (None, "")})
        return result


def start_plex_signin(client_id, session=None):
    session = session or requests
    headers = {"Accept": "application/json", "X-Plex-Product": "ESP32 Now Playing",
               "X-Plex-Client-Identifier": client_id}
    response = session.post("https://plex.tv/api/v2/pins", headers=headers,
                            data={"strong": "true"}, timeout=10)
    response.raise_for_status()
    pin = response.json()
    auth_url = ("https://app.plex.tv/auth#?clientID=" + quote(client_id) + "&code=" + quote(pin["code"]) +
                "&context%5Bdevice%5D%5Bproduct%5D=ESP32%20Now%20Playing")
    return {"id": pin["id"], "code": pin["code"], "auth_url": auth_url}


def check_plex_signin(client_id, pin_id, code, session=None):
    session = session or requests
    headers = {"Accept": "application/json", "X-Plex-Client-Identifier": client_id}
    response = session.get(f"https://plex.tv/api/v2/pins/{int(pin_id)}", headers=headers,
                           params={"code": code}, timeout=10)
    response.raise_for_status()
    return response.json().get("authToken")
