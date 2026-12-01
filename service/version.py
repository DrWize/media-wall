"""Service release version; keep the Docker Compose image tag in sync."""
VERSION = '1.4.5'

# Release packaging writes this file so the timestamp survives service restarts.
import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo


def build_date():
    try:
        metadata = json.loads(Path(__file__).with_name('build-info.json').read_text(encoding='utf-8'))
        built = datetime.fromisoformat(metadata['built_at'])
        if built.tzinfo is None:
            return 'unavailable'
        return built.astimezone(ZoneInfo('Europe/Stockholm')).strftime('%Y-%m-%d %H:%M %Z')
    except (OSError, ValueError, KeyError, TypeError):
        return 'unavailable'


BUILD_DATE = build_date()
