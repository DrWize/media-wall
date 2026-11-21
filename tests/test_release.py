import hashlib
import importlib.util
import json
import tarfile
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch


spec = importlib.util.spec_from_file_location(
    'build_release', Path(__file__).resolve().parents[1] / 'scripts/build-release.py')
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.candidates = sorted(release.REQUIRED)
        for name in self.candidates:
            self.write(name, b'fixture\r\n')

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    def test_bundle_is_linux_ready_hashed_and_preserves_binary_assets(self):
        self.write('service/fixture.png', b'\x89PNG\r\n\x1a\n\x00fixture')
        archive, checksum, count = release.build_release(
            self.root, 'preview-1', self.candidates + ['service/fixture.png'])
        self.assertEqual(count, len(self.candidates) + 2)
        self.assertEqual(checksum.read_text().split()[0], hashlib.sha256(archive.read_bytes()).hexdigest())
        with tarfile.open(archive) as bundle:
            prefix = 'media-wall-platform-preview-1/'
            manifest = json.load(bundle.extractfile(prefix + 'release-manifest.json'))
            self.assertEqual(len(manifest['files']), count)
            metadata = json.load(bundle.extractfile(prefix + 'service/build-info.json'))
            self.assertRegex(metadata['built_at'], r'^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z$')
            for entry in manifest['files']:
                content = bundle.extractfile(prefix + entry['path']).read()
                self.assertEqual(entry['sha256'], hashlib.sha256(content).hexdigest())
            self.assertEqual(bundle.extractfile(prefix + 'deploy/native/install.sh').read(), b'fixture\n')
            self.assertEqual(bundle.getmember(prefix + 'deploy/native/install.sh').mode, 0o755)
            self.assertEqual(bundle.extractfile(prefix + 'service/fixture.png').read(), b'\x89PNG\r\n\x1a\n\x00fixture')

    def test_private_generated_and_traversal_candidates_are_rejected(self):
        for name in ['.local/credentials.txt', '.storage/config', 'service/__pycache__/app.pyc',
                     'desktop/bin/app.exe', 'service/downloads/setup.exe', 'service/sessions.json',
                     'config/display-service.yaml', 'service/build-info.json', 'docker/.env', '.env.production', '../outside.py',
                     '/outside.py', 'service\\app.py', 'C:/outside.py']:
            with self.subTest(name=name), self.assertRaises(ValueError):
                release.release_files(self.root, self.candidates + [name])

    def test_credential_patterns_fail_without_disclosing_the_match(self):
        secret = b'ghp_' + b'x' * 36
        self.write('service/fixture.py', secret)
        with self.assertRaisesRegex(ValueError, 'Credential pattern') as error:
            release.build_release(self.root, 'private', self.candidates + ['service/fixture.py'])
        self.assertNotIn(secret.decode(), str(error.exception))
        self.assertFalse((self.root / '.local/releases').exists())

    def test_required_files_release_ids_and_existing_outputs_are_checked(self):
        with self.assertRaisesRegex(ValueError, 'Missing required'):
            release.build_release(self.root, 'missing', [])
        for identity in ['../escape', '/absolute', 'name/child', '']:
            with self.subTest(identity=identity), self.assertRaises(ValueError):
                release.build_release(self.root, identity, self.candidates)
        release.build_release(self.root, 'once', self.candidates)
        with self.assertRaisesRegex(ValueError, 'already exists'):
            release.build_release(self.root, 'once', self.candidates)

    def test_same_source_and_timestamp_produce_identical_bundle_bytes(self):
        with tempfile.TemporaryDirectory() as other, patch.object(release, 'datetime') as clock:
            clock.now.return_value = datetime(2026, 11, 21, 13, 30, tzinfo=timezone.utc)
            second = Path(other)
            for name in self.candidates:
                path = second / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes((self.root / name).read_bytes())
            first_archive, _, _ = release.build_release(self.root, 'same', self.candidates)
            second_archive, _, _ = release.build_release(second, 'same', self.candidates)
            self.assertEqual(first_archive.read_bytes(), second_archive.read_bytes())


if __name__ == '__main__':
    unittest.main()
