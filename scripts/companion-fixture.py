"""Synthetic engine for the isolated clean-HA companion acceptance target."""
import json
import os
from pathlib import Path
import signal

from PIL import Image
from service.settings import SettingsStore
from service.state import LiveState
from service.web import start_preview


root = Path('/data')
store = SettingsStore(root, environ={})
config = store.snapshot()
config['media']['sources'] = [{'id': 'fixture', 'label': 'Synthetic player',
                              'video': {'entity': 'media_player.fixture', 'kind': 'apple_tv'}}]
if not config['displays']:
    config['displays'] = [{'id': 'fixture-screen', 'type': 'web', 'name': 'Synthetic media', 'source_ids': ['fixture']}]
store.save(config)
live = LiveState()
live.update([{'id': 'fixture', 'title': 'Across the Islands', 'subtitle': 'Synthetic programme', 'state': 'playing'},
             {'id': 'other', 'title': 'Unassigned'}])
live.put_artwork('fixture', Image.new('RGB', (320, 480), '#408779'))
server = start_preview(8090, '0.0.0.0', settings=store, live_state=live)
display = store.snapshot()['displays'][0]
pairing = root / 'pairing.json'
pairing.write_text(json.dumps({'link': f"http://engine:8090/wall/pair/{display['id']}/{display['web_token']}"}))
os.chmod(pairing, 0o600)
try:
    signal.pause()
finally:
    server.shutdown()
    server.server_close()
