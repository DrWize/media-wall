"""Validate source bundles before any extraction or privileged installation."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import tarfile

ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{0,100}')
SHA = re.compile(r'[a-f0-9]{64}')
REQUIRED = {'service/app.py', 'service/version.py', 'requirements-service.txt',
            'requirements-native.lock', 'deploy/native/install.sh', 'deploy/native/update.sh',
            'deploy/native/upgrade.sh', 'deploy/native/backup.sh', 'deploy/native/restore.sh',
            'deploy/native/rollback.sh', 'deploy/native/validate-backup.py', 'scripts/check-health.py'}


def checksum(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def safe_path(name):
    if not isinstance(name, str):
        return False
    path = PurePosixPath(name)
    return (isinstance(name, str) and bool(name) and not path.is_absolute()
            and '\\' not in name and ':' not in name and '..' not in path.parts
            and str(path) == name and not any(ord(c) < 32 for c in name))


def validate(package, expected):
    if not SHA.fullmatch(expected) or checksum(package) != expected:
        raise ValueError('Package SHA-256 mismatch')
    with tarfile.open(package, 'r:gz') as archive:
        members = archive.getmembers()
        if not members or len(members) > 20000:
            raise ValueError('Invalid source archive size')
        names = set()
        total = 0
        for member in members:
            if (not member.isfile() or not safe_path(member.name) or member.name in names
                    or member.size > 128 * 1024 * 1024):
                raise ValueError('Unsafe or duplicate archive entry')
            names.add(member.name)
            total += member.size
        if total > 1024 * 1024 * 1024:
            raise ValueError('Source archive is too large')
        manifests = [m for m in members if m.name.count('/') == 1 and m.name.endswith('/release-manifest.json')]
        if len(manifests) != 1 or manifests[0].size > 4 * 1024 * 1024:
            raise ValueError('Missing or oversized release manifest')
        manifest = json.load(archive.extractfile(manifests[0]))
        if not isinstance(manifest, dict) or not isinstance(manifest.get('files'), list):
            raise ValueError('Invalid release manifest')
        release = manifest.get('release_id', '')
        if not isinstance(release, str) or not ID.fullmatch(release) or manifest.get('project') != 'media-wall-platform':
            raise ValueError('Unexpected release identity')
        prefix = 'media-wall-platform-' + release + '/'
        files = {}
        for entry in manifest.get('files', []):
            if not isinstance(entry, dict):
                raise ValueError('Invalid manifest entry')
            name, digest = entry.get('path'), entry.get('sha256')
            if (not safe_path(name) or name in files or name == 'release-manifest.json'
                    or not isinstance(digest, str) or not SHA.fullmatch(digest)):
                raise ValueError('Invalid manifest entry')
            files[name] = digest
        if not REQUIRED <= files.keys() or names != {prefix + name for name in files} | {prefix + 'release-manifest.json'}:
            raise ValueError('Archive contents differ from the required manifest')
        for name, digest in files.items():
            with archive.extractfile(prefix + name) as stream:
                if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
                    raise ValueError('Manifest file checksum mismatch: ' + name)
    return {'release_id': release, 'sha256': expected, 'bytes': total, 'files': files, 'prefix': prefix}


def extract(package, expected, destination):
    record = validate(package, expected)
    destination = Path(destination)
    destination.mkdir(mode=0o700)  # Never extract into an existing tree.
    with tarfile.open(package, 'r:gz') as archive:
        for member in archive:
            relative = member.name[len(record['prefix']):]
            target = destination / relative
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            with archive.extractfile(member) as source, target.open('xb') as output:
                while chunk := source.read(1024 * 1024):
                    output.write(chunk)
            target.chmod(0o755 if relative.endswith('.sh') else 0o644)
    return record
