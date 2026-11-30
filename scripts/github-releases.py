"""Host-side staging from an explicitly trusted GitHub release repository."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
from urllib.request import Request, urlopen

TAG = re.compile(r'v?(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)')
LIMIT = 128 * 1024 * 1024
INSTALLER = 'MediaWallDisplay-Setup.exe'
VIEWER_TAG = 'windows-v'


def version(value):
    match = TAG.fullmatch(value)
    return tuple(map(int, match.groups())) if match else None


def get(url, token, accept, limit, destination=None):
    request = Request(url, headers={'Accept': accept, 'X-GitHub-Api-Version': '2022-11-28'})
    # Release assets may redirect to a signed object URL. Never forward the token there.
    request.add_unredirected_header('Authorization', 'Bearer ' + token)
    with urlopen(request, timeout=30) as response:
        if destination is None:
            data = response.read(limit + 1)
            if len(data) > limit:
                raise ValueError('Release metadata exceeded its size limit')
            return data
        with destination.open('xb') as stream:
            remaining = limit
            while block := response.read(1024 * 1024):
                remaining -= len(block)
                if remaining < 0:
                    raise ValueError('Release archive exceeded its size limit')
                stream.write(block)


def extract(archive, destination):
    with tarfile.open(archive, 'r:gz') as package:
        members = package.getmembers()
        if (len(members) > 20000 or sum(item.size for item in members) > 512 * 1024 * 1024
                or any(not item.isfile() and not item.isdir() for item in members)):
            raise ValueError('Invalid native release archive')
        package.extractall(destination, members=members, filter='data')


def github_source(config):
    repository = config['repository']
    if not re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository):
        raise ValueError('Invalid GitHub repository')
    token_file = Path(config['token_file'])
    if os.name != 'nt' and (token_file.stat().st_mode & (stat.S_IRWXG | stat.S_IRWXO)):
        raise ValueError('GitHub credential file must be private')
    token = token_file.read_text(encoding='utf-8').strip()
    if not token:
        raise ValueError('GitHub credential file is empty')
    return 'https://api.github.com/repos/' + repository, token


def release_asset(api, token, release, name, limit, destination=None):
    identifier = next((asset['id'] for asset in release['assets'] if asset['name'] == name), None)
    if type(identifier) is not int or identifier <= 0:
        raise ValueError('Missing or invalid release asset')
    return get(f'{api}/releases/assets/{identifier}', token, 'application/octet-stream',
               limit, destination)


def read_checksum(data, filename):
    expected = data.decode('ascii').split()
    if len(expected) != 2 or expected[1] != filename or not re.fullmatch('[a-f0-9]{64}', expected[0]):
        raise ValueError('Invalid release checksum')
    return expected[0]


def stage(worker, config):
    api, token = github_source(config)
    repository = config['repository']
    release = json.loads(get(api + '/releases/latest', token, 'application/vnd.github+json', 1024 * 1024))
    tag = release['tag_name']
    candidate = version(tag)
    if not candidate or release['draft'] or release['prerelease']:
        return 'No stable release found.'
    label = worker.release_label(worker.identity())
    installed = version(label)
    if installed is None:
        match = re.match(r'^([0-9]+\.[0-9]+\.[0-9]+)-', label)
        installed = version(match[1]) if match else None
    installed = installed or version(str(config.get('installed_version', '')))
    if installed is None:
        raise ValueError('Configure the installed release version for GitHub checks')
    if candidate <= installed:
        return 'Already on the latest stable version.'
    if (worker.releases / (tag + '.json')).exists():
        return tag + ' is ready to install.'
    def asset(name, limit, destination=None):
        return release_asset(api, token, release, name, limit, destination)

    if worker.lc:
        metadata = json.loads(asset('media-wall-image.json', 16384))
        image = metadata['image']
        image_prefix = 'ghcr.io/' + repository.lower()
        if (metadata.get('tag') != tag
                or not re.fullmatch(re.escape(image_prefix) + r'@sha256:[a-f0-9]{64}', image)):
            raise ValueError('Invalid Docker release digest')
        worker.lc.docker('pull', image)
        worker.register(tag, image)
    else:
        archive_name = f'media-wall-platform-{tag}.tar.gz'
        with tempfile.TemporaryDirectory(dir=worker.state) as directory:
            directory = Path(directory)
            archive = directory / archive_name
            expected = read_checksum(asset(archive_name + '.sha256', 4096), archive_name)
            asset(archive_name, LIMIT, archive)
            with archive.open('rb') as stream:
                actual = hashlib.file_digest(stream, 'sha256').hexdigest()
            if actual != expected:
                raise ValueError('Native release checksum mismatch')
            source = directory / 'source'
            source.mkdir()
            extract(archive, source)
            source /= archive_name.removesuffix('.tar.gz')
            manifest = json.loads((source / 'release-manifest.json').read_text(encoding='utf-8'))
            if manifest.get('release_id') != tag or manifest.get('project') != 'media-wall-platform':
                raise ValueError('Native release manifest does not match the tag')
            target = Path('/opt/media-wall/releases') / tag
            if target.exists() or target.is_symlink():
                raise ValueError('Release directory already exists. Review it on the host.')
            try:
                subprocess.run(['bash', '/opt/media-wall/current/deploy/native/update.sh', str(source), tag],
                               check=True, timeout=1800)
                worker.register(tag, target)
            except Exception:
                if target.is_dir() and not target.is_symlink():
                    shutil.rmtree(target)
                raise
    worker.refresh_catalog()
    return tag + ' is ready to install.'


def stage_viewer(worker, config):
    api, token = github_source(config)
    releases = []
    for page in range(1, 11):
        batch = json.loads(get(f'{api}/releases?per_page=100&page={page}', token,
                               'application/vnd.github+json', 8 * 1024 * 1024))
        releases.extend(release for release in batch if not release['draft'] and not release['prerelease']
                        and release['tag_name'].startswith(VIEWER_TAG)
                        and version(release['tag_name'].removeprefix(VIEWER_TAG)))
        if len(batch) < 100:
            break
    if not releases:
        return 'No stable Windows viewer installer found.'
    release = max(releases, key=lambda item: version(item['tag_name'].removeprefix(VIEWER_TAG)))
    tag = release['tag_name']
    viewer_version = tag.removeprefix(VIEWER_TAG)
    current = worker.viewer_record()
    if current and version(current['version']) >= version(viewer_version):
        return 'The latest Windows viewer installer is available.'
    expected = read_checksum(release_asset(api, token, release, INSTALLER + '.sha256', 4096), INSTALLER)
    with tempfile.TemporaryDirectory(dir=worker.state) as directory:
        installer = Path(directory) / INSTALLER
        release_asset(api, token, release, INSTALLER, LIMIT, installer)
        worker.prepare_viewer(viewer_version, installer, expected)
    return 'Windows viewer ' + viewer_version + ' is ready to download.'
