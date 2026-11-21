"""Build local HA runtime packaging with canonical engine renderer assets."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import zipfile


def build(root, release_id):
    root = Path(root).resolve()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', release_id):
        raise ValueError('Invalid release ID')
    destination = root / '.local/companion' / release_id
    if destination.exists():
        raise ValueError('Companion output already exists')
    source = root / 'custom_components/media_wall'
    runtime = destination / 'custom_components/media_wall'
    frontend = runtime / 'frontend'
    frontend.mkdir(parents=True)
    for path in sorted(source.rglob('*')):
        if not path.is_file() or '__pycache__' in path.parts:
            continue
        if path.is_symlink() or path.suffix not in ('.py', '.json', '.js'):
            raise ValueError('Unexpected companion source')
        target = runtime / path.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(path.read_text(encoding='utf-8'), encoding='utf-8', newline='\n')
    shared = ('renderer.js', 'wall.css', 'display-menu.css')
    for name in shared:
        shutil.copyfile(root / 'service' / name, frontend / name)
    menu = 'globalThis.MediaWallMenuSpec=' + (root / 'service/display_menu.json').read_text() + ';\n'
    menu += (root / 'service/display-menu.js').read_text()
    (frontend / 'display-menu.js').write_text(menu, encoding='utf-8', newline='\n')
    html = (root / 'service/wall.html').read_text()
    template = html[html.index('<main'):html.index('</main>') + len('</main>')]
    (frontend / 'template.html').write_text(template, encoding='utf-8', newline='\n')
    # Use the same engine gear, not a separate companion icon design.
    import sys
    sys.path.insert(0, str(root))
    from service.menu_assets import gear_svg
    (frontend / 'display-gear.svg').write_bytes(gear_svg())
    manifest = {str(path.relative_to(destination)).replace('\\', '/'):
                hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted(runtime.rglob('*')) if path.is_file()}
    (destination / 'companion-files.json').write_text(json.dumps(manifest, indent=2) + '\n')
    archive = destination.parent / (destination.name + '.zip')
    if archive.exists():
        raise ValueError('Companion archive already exists')
    with zipfile.ZipFile(archive, 'w', compression=zipfile.ZIP_DEFLATED) as bundle:
        for name in manifest:
            bundle.write(destination / name, name)
    print(f'Companion runtime: {runtime}')
    print(f'Companion archive: {archive}')
    return destination


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release-id', required=True)
    args = parser.parse_args()
    build(Path(__file__).resolve().parents[1], args.release_id)
