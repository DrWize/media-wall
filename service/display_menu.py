"""Canonical navigation labels, native IDs and presentation timings."""
import json
from pathlib import Path

SPEC = json.loads(Path(__file__).with_name('display_menu.json').read_text(encoding='utf-8'))


def timings(config=None):
    config = config or {}
    return {'menu_timeout_seconds': config.get('overlay_seconds', SPEC['menu_timeout_seconds']),
            'source_rotation_seconds': config.get('source_rotation_seconds', SPEC['source_rotation_seconds']),
            'watercan_display_seconds': config.get('watercan_display_seconds', SPEC['watercan_display_seconds']),
            'weather_display_seconds': config.get('weather_display_seconds', SPEC['weather_display_seconds']),
            'menu_interaction': config.get('display_menu', {}).get('interaction', 'tap_info'),
            'gear_visibility': config.get('display_menu', {}).get('gear_visibility', 'on_tap')}


def native_tabs(page, watercan=False, weather=False):
    if not (watercan or weather or page in (3, 4)):
        return []
    enabled = {'media', *(['watercan'] if watercan or page == 3 else []),
               *(['weather'] if weather or page == 4 else [])}
    return [(item['native_ids'][str(page)], item['label'],
             item['key'] != {1: 'media', 3: 'watercan', 4: 'weather'}[page])
            for item in SPEC['pages'] if item['key'] in enabled]
