"""Canonical navigation labels, native IDs and presentation timings."""
import json
from pathlib import Path

SPEC = json.loads(Path(__file__).with_name('display_menu.json').read_text(encoding='utf-8'))


def timings(config=None):
    config = config or {}
    return {'menu_timeout_seconds': config.get('overlay_seconds', SPEC['menu_timeout_seconds']),
            'source_rotation_seconds': config.get('source_rotation_seconds', SPEC['source_rotation_seconds'])}


def native_tabs(page, watercan=False, weather=False):
    if not (watercan or weather or page in (3, 4)):
        return []
    enabled = {'media', *(['watercan'] if watercan or page == 3 else []),
               *(['weather'] if weather or page == 4 else [])}
    return [(item['native_ids'][str(page)], item['label'],
             item['key'] != {1: 'media', 3: 'watercan', 4: 'weather'}[page])
            for item in SPEC['pages'] if item['key'] in enabled]
