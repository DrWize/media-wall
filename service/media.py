"""Pure media helpers shared by the physical display and browser preview."""
from datetime import datetime
import math
import time

from PIL import Image, ImageDraw, ImageFont, ImageOps


def is_tv_audio(player, attributes):
    """TV input on Sonos carries another player's sound, not separate media."""
    if str(attributes.get('source') or '').strip().casefold() != 'tv':
        return False
    # Sonos TV input is not artwork-bearing playback, even without an association.
    # Retain the older configurable rule for other legacy music-slot players.
    return player.get('kind') == 'sonos' or (
        player.get('_slot') == 'music' and player.get('suppress_tv_audio', True))


def playback_card(source):
    """Show known playback metadata when no usable artwork is available."""
    canvas = Image.new('RGB', (640, 640), '#08090b')
    draw = ImageDraw.Draw(canvas)

    def lines(value, size, y, count, color):
        font = ImageFont.load_default(size=size)
        text = ' '.join(str(value or '').split())
        for index in range(count):
            if not text:
                break
            end = len(text)
            while end > 1 and draw.textlength(text[:end], font=font) > 560:
                end -= 1
            if end < len(text) and ' ' in text[:end]:
                end = text.rfind(' ', 0, end)
            line, text = text[:end], text[end:].lstrip()
            if index == count - 1 and text:
                while line and draw.textlength(line + '...', font=font) > 560:
                    line = line[:-1]
                line += '...'
            draw.text((40, y + index * (size + 12)), line, font=font, fill=color)

    lines(source.get('source_name') or source.get('label'), 28, 52, 1, '#f1d7ac')
    lines(source.get('title'), 36, 126, 6, '#ffffff')
    lines(source.get('artist') or source.get('subtitle'), 24, 450, 2, '#d6dce5')
    lines('Artwork unavailable', 18, 568, 1, '#a6adb6')
    return canvas


def playback_position(position, duration=None, state=None, updated_at=None, now=None):
    """Resolve HA's position at this poll; never invent an absent position."""
    def number(value):
        try:
            result = float(value)
            return result if math.isfinite(result) else None
        except (TypeError, ValueError, OverflowError):
            return None

    position = number(position)
    if position is None:
        return None
    if state == 'playing' and updated_at:
        try:
            stamp = datetime.fromisoformat(updated_at.replace('Z', '+00:00'))
            # An unspecified timezone is not a reliable playback anchor.
            if stamp.tzinfo is not None:
                position += max(0, (time.time() if now is None else now) - stamp.timestamp())
        except (AttributeError, TypeError, ValueError, OverflowError):
            pass
    position = max(0, position)
    duration = number(duration)
    return min(position, duration) if duration is not None and duration > 0 else position


def fit_artwork(image, size):
    image = ImageOps.exif_transpose(image).convert('RGB')
    fitted = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
    canvas = Image.new('RGB', size, '#08090b')
    canvas.paste(fitted, ((size[0] - fitted.width) // 2, (size[1] - fitted.height) // 2))
    return canvas


def select_source(sources, selected=None, advance=False):
    ids = [source['id'] for source in sources]
    if not ids:
        return None
    if selected not in ids:
        return sources[0]
    return sources[(ids.index(selected) + int(advance)) % len(sources)]
