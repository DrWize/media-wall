"""Original gear geometry shared by browser SVG and native SD PNG."""
import hashlib
import io
import math

from PIL import Image, ImageDraw
from service.sd_storage import SDArtworkStore, SDStorageError


def gear_points():
    return [(24 + radius * math.cos(math.pi * i / 16),
             24 + radius * math.sin(math.pi * i / 16))
            for i in range(32) for radius in [20 if i % 4 in (1, 2) else 16]]


def gear_svg():
    points = ' '.join(f'{x:.2f},{y:.2f}' for x, y in gear_points())
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48">'
            f'<mask id="hole"><rect width="48" height="48" fill="white"/>'
            f'<circle cx="24" cy="24" r="7" fill="black"/></mask>'
            f'<polygon points="{points}" fill="#edf0f5" mask="url(#hole)"/></svg>').encode()


def gear_png():
    image = Image.new('RGB', (192, 192), '#08090b')
    draw = ImageDraw.Draw(image)
    draw.polygon([(x*4, y*4) for x, y in gear_points()], fill='#edf0f5')
    draw.ellipse((68, 68, 124, 124), fill='#08090b')
    out = io.BytesIO()
    image.resize((48, 48), Image.Resampling.LANCZOS).save(out, 'PNG')
    return out.getvalue()


GEAR_PATH = '/poster/menu-' + hashlib.sha256(gear_png()).hexdigest()[:16] + '.png'


class MenuSDStore(SDArtworkStore):
    INDEX = '/poster/menu-index.json'

    @staticmethod
    def managed(path):
        import re
        return bool(re.fullmatch(r'/poster/menu-[0-9a-f]{16}\.png', path or ''))

    def ensure_gear(self):
        if not self.loaded:
            self.load()
        data = gear_png()
        digest = hashlib.sha256(data).hexdigest()
        path = '/poster/menu-' + digest[:16] + '.png'
        if path not in self.files:
            status = self.status()
            if int(status['used']) + len(data) + self.RESERVE > int(status['total'])*8//10:
                raise SDStorageError('Screen control icon storage limit reached')
            self.write_verified(path, data)
            self.index['items'][path] = {'path': path, 'size': len(data), 'sha256': digest, 'last_displayed': self.clock()}
            self.save_index()
        return path
