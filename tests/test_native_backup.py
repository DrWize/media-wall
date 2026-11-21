import importlib.util
import io
import tarfile
import tempfile
import unittest
from pathlib import Path


spec = importlib.util.spec_from_file_location(
    'validate_backup', Path(__file__).resolve().parents[1] / 'deploy/native/validate-backup.py')
validator = importlib.util.module_from_spec(spec)
spec.loader.exec_module(validator)


class NativeBackupTests(unittest.TestCase):
    def archive(self, extra=()):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        path = Path(root.name) / 'backup.tar.gz'
        with tarfile.open(path, 'w:gz') as archive:
            for name in ('etc/media-wall', 'var/lib/media-wall', 'opt/media-wall/releases/r1'):
                member = tarfile.TarInfo(name)
                member.type = tarfile.DIRTYPE
                archive.addfile(member)
            current = tarfile.TarInfo('opt/media-wall/current')
            current.type = tarfile.SYMTYPE
            current.linkname = '/opt/media-wall/releases/r1'
            archive.addfile(current)
            for member in extra:
                archive.addfile(member, io.BytesIO(b''))
        return path

    def test_valid_backup_includes_runtime_symlinks(self):
        python = tarfile.TarInfo('opt/media-wall/releases/r1/.venv/bin/python')
        python.type = tarfile.SYMTYPE
        python.linkname = '/opt/media-wall/python/cpython/bin/python3.14'
        validator.validate(self.archive([python]))

    def test_similarly_named_paths_and_traversal_are_rejected(self):
        for name in ('etc/media-wall-other/secret', 'opt/media-wall-other/file',
                     'etc/systemd/system/media-wall-evil.service',
                     '/etc/passwd', 'var/lib/media-wall/../outside'):
            with self.subTest(name=name), self.assertRaises(ValueError):
                validator.validate(self.archive([tarfile.TarInfo(name)]))

    def test_external_links_devices_and_link_children_are_rejected(self):
        link = tarfile.TarInfo('var/lib/media-wall/link')
        link.type = tarfile.SYMTYPE
        link.linkname = '/etc/passwd'
        with self.assertRaises(ValueError):
            validator.validate(self.archive([link]))
        link.linkname = '../../../../../etc/passwd'
        with self.assertRaises(ValueError):
            validator.validate(self.archive([link]))
        link.linkname = '/var/lib/media-wall/other'
        with self.assertRaises(ValueError):
            validator.validate(self.archive([link, tarfile.TarInfo('var/lib/media-wall/link/file')]))
        device = tarfile.TarInfo('var/lib/media-wall/device')
        device.type = tarfile.CHRTYPE
        with self.assertRaises(ValueError):
            validator.validate(self.archive([device]))

    def test_duplicate_and_incomplete_archives_are_rejected(self):
        with self.assertRaises(ValueError):
            validator.validate(self.archive([tarfile.TarInfo('var/lib/media-wall')]))
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'empty.tar.gz'
            with tarfile.open(path, 'w:gz'):
                pass
            with self.assertRaises(ValueError):
                validator.validate(path)


if __name__ == '__main__':
    unittest.main()
