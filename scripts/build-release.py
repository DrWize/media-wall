"""Build an isolated VM source bundle from reviewed Git-visible files."""
import argparse
import gzip
import hashlib
import io
import json
import re
import subprocess
import tarfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath


PRIVATE_PARTS = {'.git', '.local', '.venv', '.storage', '__pycache__', '.pio',
                 'bin', 'obj', 'node_modules', '.cache'}
PRIVATE_NAMES = {'.env', 'settings.json', 'sessions.json', 'credentials.txt',
                 'credentials.json', 'device.json'}
PRIVATE_SUFFIXES = {'.exe', '.dll', '.pyc', '.pem', '.key', '.pfx', '.p12',
                    '.sqlite', '.sqlite3', '.log', '.bak', '.bin', '.elf', '.map',
                    '.zip', '.gz', '.tgz'}
BINARY_SUFFIXES = {'.png', '.ico', '.jpg', '.jpeg', '.bmp', '.gif', '.webp'}
SECRET_PATTERN = re.compile(
    rb'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|'
    rb'\bgh[pousr]_[A-Za-z0-9]{30,}\b|\bgithub_pat_[A-Za-z0-9_]{50,}\b|'
    rb'\beyJ[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\.[A-Za-z0-9_-]{15,}\b')
REQUIRED = {'README.md', 'requirements-service.txt', 'requirements-native.lock',
            'service/app.py', 'config/vm-web.example.yaml',
            'deploy/native/install.sh', 'deploy/native/media-wall.service'}


def candidate_paths(root):
    result = subprocess.run(
        ['git', 'ls-files', '--cached', '--others', '--exclude-standard', '-z'],
        cwd=root, check=True, stdout=subprocess.PIPE)
    return sorted(set(filter(None, result.stdout.decode('utf-8').split('\0'))))


def release_files(root, candidates):
    """Fail closed on unsafe candidates; leave private bytes out of diagnostics."""
    root = Path(root).resolve()
    files = {}
    for name in sorted(set(candidates)):
        relative = PurePosixPath(name)
        parts = {part.lower() for part in relative.parts}
        if (relative.is_absolute() or '\\' in name or ':' in name
                or '..' in relative.parts or str(relative) != name):
            raise ValueError(f'Unsafe release path: {name}')
        if (parts & PRIVATE_PARTS or relative.name.lower() in PRIVATE_NAMES
                or relative.name.lower().startswith('.env.')
                or relative.suffix.lower() in PRIVATE_SUFFIXES
                    or name.lower() in {'config/display-service.yaml', 'service/build-info.json'}):
            raise ValueError(f'Private or generated release candidate: {name}')
        path = root / name
        if (not path.resolve().is_relative_to(root)
                or any(parent.is_symlink() for parent in [path, *path.parents]
                       if parent != root and parent.is_relative_to(root))):
            raise ValueError(f'Symlink release candidate: {name}')
        content = path.read_bytes()
        if SECRET_PATTERN.search(content):
            raise ValueError(f'Credential pattern in release candidate: {name}')
        if relative.suffix.lower() not in BINARY_SUFFIXES and b'\0' not in content:
            try:
                content.decode('utf-8')
            except UnicodeDecodeError:
                pass
            else:
                content = content.replace(b'\r\n', b'\n')
        files[name] = content
    if REQUIRED - files.keys():
        raise ValueError('Missing required release files: ' + ', '.join(sorted(REQUIRED - files.keys())))
    return files


def build_release(root, release_id, candidates=None):
    root = Path(root).resolve()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]*', release_id):
        raise ValueError('Use a release ID containing letters, numbers, dots, underscores or hyphens')
    files = release_files(root, candidate_paths(root) if candidates is None else candidates)
    prefix = f'media-wall-platform-{release_id}'
    destination = root / '.local' / 'releases' / f'{prefix}.tar.gz'
    checksum = destination.with_name(destination.name + '.sha256')
    if destination.exists() or checksum.exists():
        raise ValueError('Release bundle already exists; choose a new release ID')
    built_at = datetime.now(timezone.utc).isoformat(timespec='seconds').replace('+00:00', 'Z')
    files['service/build-info.json'] = (json.dumps({'built_at': built_at}) + '\n').encode('utf-8')
    manifest = {'release_id': release_id, 'project': 'media-wall-platform',
                'content': 'source only; no installation runtime or private configuration',
                'files': [{'path': name, 'sha256': hashlib.sha256(data).hexdigest()}
                          for name, data in files.items()]}
    files['release-manifest.json'] = (json.dumps(manifest, indent=2) + '\n').encode()
    # Output always stays beneath the ignored local workspace, including when
    # a user has replaced one of its directories with a symlink.
    if not destination.resolve().is_relative_to(root / '.local'):
        raise ValueError('Release output must stay inside the project .local directory')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open('xb') as raw:
        with gzip.GzipFile(fileobj=raw, filename='', mode='wb', mtime=0) as compressed:
            with tarfile.open(fileobj=compressed, mode='w') as archive:
                for name, data in sorted(files.items()):
                    info = tarfile.TarInfo(f'{prefix}/{name}')
                    info.size = len(data)
                    info.mode = 0o755 if name.endswith('.sh') else 0o644
                    archive.addfile(info, io.BytesIO(data))
    digest = hashlib.sha256(destination.read_bytes()).hexdigest()
    checksum.write_text(f'{digest}  {destination.name}\n', encoding='utf-8')
    return destination, checksum, len(files) - 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release-id', required=True)
    args = parser.parse_args()
    try:
        archive, checksum, count = build_release(Path(__file__).resolve().parents[1], args.release_id)
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{error}\n')
    print(f'Bundled {count} source files: {archive}\nChecksum: {checksum}')


if __name__ == '__main__':
    main()
