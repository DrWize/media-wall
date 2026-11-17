"""Read-only setup playback identification, separate from enriched screen preview."""
import io
import threading
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import requests
from PIL import Image

from service.onboarding import progress
from service.media import is_tv_audio


class PlaybackProbe:
    def __init__(self):
        self.lock = threading.Lock()
        self.pictures = {}

    def scan(self, store):
        settings = store.snapshot()
        ha = settings['connections']['home_assistant']
        if not ha.get('url') or not ha.get('token'):
            raise ValueError('Connect Home Assistant in Connections, then retry.')
        # Invalidate old artwork even if this check fails.
        with self.lock:
            self.pictures = {}
        response = requests.get(ha['url'].rstrip('/') + '/api/states',
                                headers={'Authorization': 'Bearer ' + ha['token']}, timeout=8)
        response.raise_for_status()
        states = response.json()
        if not isinstance(states, list) or any(not isinstance(s, dict) for s in states):
            raise ValueError('Home Assistant returned invalid playback data. Retry the check.')
        known = {s.get('entity_id'): s for s in states}
        players, pictures = [], {}
        for player in progress(settings)['players']:
            state = known.get(player['entity'], {})
            attrs = state.get('attributes') or {}
            if not isinstance(attrs, dict):
                attrs = {}
            tv_audio = is_tv_audio(player, attrs)
            picture = attrs.get('entity_picture')
            # Native HA artwork only. Never pass credentials to another origin.
            if isinstance(picture, str) and not tv_audio:
                target = urljoin(ha['url'].rstrip('/') + '/', picture)
                origin, parsed = urlparse(ha['url']), urlparse(target)
                if (parsed.scheme, parsed.netloc) == (origin.scheme, origin.netloc):
                    pictures[player['entity']] = (ha['url'], ha['token'], target)
            text = lambda key: str(attrs.get(key) or '')[:512]
            playback = str(state.get('state') or 'unavailable')
            players.append({'entity': player['entity'], 'state': playback,
                            'title': text('media_title'), 'artist': text('media_artist'),
                            'app': text('app_name') or text('source'),
                            'tv_audio': tv_audio,
                            'has_artwork': player['entity'] in pictures})
        with self.lock:
            self.pictures = pictures
        return {'checked_at': datetime.now(timezone.utc).isoformat(), 'players': players}

    def artwork(self, store, entity):
        with self.lock:
            picture = self.pictures.get(entity)
        ha = store.snapshot()['connections']['home_assistant']
        if not picture or picture[:2] != (ha.get('url'), ha.get('token')):
            return None
        # Reject redirects and cap the download and decode before making a thumbnail.
        with requests.get(picture[2], headers={'Authorization': 'Bearer ' + ha['token']},
                          timeout=8, stream=True, allow_redirects=False) as response:
            if response.status_code != 200:
                return None
            data = bytearray()
            for chunk in response.iter_content(65536):
                data.extend(chunk)
                if len(data) > 2 * 1024 * 1024:
                    return None
        with Image.open(io.BytesIO(data)) as image:
            if image.width * image.height > 16_000_000:
                return None
            image.thumbnail((160, 160))
            output = io.BytesIO()
            image.convert('RGB').save(output, 'PNG')
            return output.getvalue()
