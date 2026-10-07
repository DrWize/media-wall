"""Export browser icons from the original imagegen master (requires Pillow)."""
from pathlib import Path
from PIL import Image

root = Path(__file__).resolve().parents[1] / 'service' / 'app_icons'
with Image.open(root / 'master.png') as source:
    master = source.convert('RGB')
    if master.width != master.height:
        raise ValueError('App icon master must be square')
    for size in (16, 32, 180, 192, 512):
        master.resize((size, size), Image.Resampling.LANCZOS).save(root / f'icon-{size}.png')
    master.save(root / 'favicon.ico', sizes=[(16, 16), (32, 32), (48, 48)])
