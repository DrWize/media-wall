"""Read-only inventory of the native release and complete recovery archives.

Can run over SSH as Python source; it never extracts archives or writes files.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import posixpath
import re
import tarfile

CURRENT = Path('/opt/media-wall/current')
BACKUPS = Path('/root/media-wall-backups')
RECEIPTS = Path('/root/media-wall-deploy/releases')
ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,150}')
SHA = re.compile(r'[a-f0-9]{64}')


def backup_info(archive):
    archive = Path(archive)
    sidecar = Path(str(archive) + '.sha256')
    identifier = archive.name.removesuffix('.tar.gz')
    if (archive.parent != BACKUPS or archive.is_symlink() or sidecar.is_symlink()
            or not ID.fullmatch(identifier)):
        raise ValueError('Unsafe backup location or ID')
    parts = sidecar.read_text(encoding='utf-8').strip().split(maxsplit=1)
    if len(parts) != 2 or not SHA.fullmatch(parts[0]) or parts[1].lstrip('*') != archive.name:
        raise ValueError('Invalid backup checksum record')
    release = None
    # backup.sh puts current before the large release/runtime trees. Streaming
    # avoids loading the whole archive just to label the release in the menu.
    with tarfile.open(archive, 'r|gz') as saved:
        for member in saved:
            if member.name.rstrip('/') == 'opt/media-wall/current' and member.issym():
                target = posixpath.normpath(posixpath.join('/opt/media-wall', member.linkname))
                release = posixpath.basename(target)
                if posixpath.dirname(target) != '/opt/media-wall/releases' or not ID.fullmatch(release):
                    raise ValueError('Unexpected release link in backup')
                break
    if not release:
        raise ValueError('Backup does not identify its matching release')
    return {'id': identifier, 'release': release, 'sha256': parts[0],
            'created': datetime.fromtimestamp(archive.stat().st_mtime, timezone.utc).isoformat()}


def inventory():
    active = CURRENT.resolve(strict=True)
    if active.parent != Path('/opt/media-wall/releases'):
        raise ValueError('Expected the standard native installation')
    backups, unavailable = [], []
    for archive in sorted(BACKUPS.glob('*.tar.gz')):
        try:
            backups.append(backup_info(archive))
        except (OSError, ValueError, tarfile.TarError):
            unavailable.append(archive.name)
    staged = {}
    for path in active.parent.iterdir():
        if path == active or not ID.fullmatch(path.name):
            continue
        staged[path.name] = None
        try:
            digest = json.loads((RECEIPTS / (path.name + '.json')).read_text(encoding='utf-8'))['sha256']
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if isinstance(digest, str) and SHA.fullmatch(digest):
            staged[path.name] = digest
    return {'installed': active.name, 'staged': staged,
            'backups': sorted(backups, key=lambda item:item['created'], reverse=True),
            'unavailable_backups': unavailable}


if __name__ == '__main__':
    print(json.dumps(inventory()))
