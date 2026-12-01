import http.cookiejar
import io
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import tarfile
import time
import subprocess
import sys
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPCookieProcessor, ProxyHandler, Request

from service import maintenance
from service.settings import SettingsStore
from service.web import start_preview

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('maintenance_worker', ROOT / 'scripts/maintenance-worker.py')
host = importlib.util.module_from_spec(spec)
spec.loader.exec_module(host)


github_spec = importlib.util.spec_from_file_location('maintenance_github', ROOT / 'scripts/github-releases.py')
github_releases = importlib.util.module_from_spec(github_spec)
github_spec.loader.exec_module(github_releases)


class GitHubReleaseTests(unittest.TestCase):
    def test_private_asset_pins_docker_digest_and_never_uses_a_tag_for_pull(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            token_file = root / 'token'
            token_file.write_text('fixture-only', encoding='utf-8')
            token_file.chmod(0o600)
            worker = Mock(state=root, releases=root)
            worker.release_label.return_value = 'v1.4.0'
            metadata = {'tag': 'v1.4.1', 'image': 'ghcr.io/fixture/project@sha256:' + 'a' * 64}
            release = {'tag_name': 'v1.4.1', 'draft': False, 'prerelease': False,
                       'assets': [{'name': 'media-wall-image.json', 'id': 42}]}
            config = {'repository': 'fixture/project', 'token_file': str(token_file)}
            with patch.object(github_releases, 'get', side_effect=[json.dumps(release), json.dumps(metadata)]):
                self.assertEqual(github_releases.stage(worker, config), 'v1.4.1 is ready to install.')
            worker.lc.docker.assert_called_once_with('pull', metadata['image'])
            worker.register.assert_called_once_with('v1.4.1', metadata['image'])
            metadata['image'] = 'ghcr.io/fixture/project:latest'
            with patch.object(github_releases, 'get', side_effect=[json.dumps(release), json.dumps(metadata)]):
                with self.assertRaisesRegex(ValueError, 'digest'):
                    github_releases.stage(worker, config)
            self.assertEqual(worker.register.call_count, 1)

    def test_viewer_release_selects_latest_stable_windows_version(self):
        releases = [
            {'tag_name': 'v9.0.0', 'draft': False, 'prerelease': False},
            {'tag_name': 'windows-v0.3.0', 'draft': False, 'prerelease': True},
            {'tag_name': 'windows-v0.2.0', 'draft': False, 'prerelease': False},
            {'tag_name': 'windows-v0.1.0', 'draft': False, 'prerelease': False},
        ]
        with tempfile.TemporaryDirectory() as directory:
            worker = Mock(state=Path(directory))
            worker.viewer_record.return_value = None
            expected = 'a' * 64
            with (patch.object(github_releases, 'github_source', return_value=('fixture', 'fixture')),
                  patch.object(github_releases, 'get', return_value=json.dumps(releases)),
                  patch.object(github_releases, 'release_asset', side_effect=[
                      f'{expected}  {github_releases.INSTALLER}'.encode(), None]) as asset):
                self.assertIn('0.2.0', github_releases.stage_viewer(worker, {}))
            self.assertEqual(asset.call_args_list[0].args[2]['tag_name'], 'windows-v0.2.0')
            self.assertEqual(worker.prepare_viewer.call_args.args[0], '0.2.0')
            self.assertEqual(worker.prepare_viewer.call_args.args[2], expected)

    def test_native_archive_rejects_traversal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            archive = root / 'fixture.tar.gz'
            with tarfile.open(archive, 'w:gz') as package:
                entry = tarfile.TarInfo('../outside')
                entry.size = 1
                package.addfile(entry, io.BytesIO(b'x'))
            destination = root / 'stage'
            destination.mkdir()
            with self.assertRaises(tarfile.FilterError):
                github_releases.extract(archive, destination)
            self.assertFalse((root / 'outside').exists())


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.exchange = self.root / 'exchange'
        (self.exchange / 'requests').mkdir(parents=True)
        self.env = patch.dict(os.environ, MEDIA_WALL_MAINTENANCE_DIR=str(self.exchange))
        self.env.start(); self.addCleanup(self.env.stop)
        self.worker = host.Worker({'backend':'native', 'state':str(self.root / 'state'),
                                  'exchange':str(self.exchange), 'url':'http://127.0.0.1:1'})
        self.worker.catalog = [{'id':'candidate', 'label':'candidate'}]
        self.worker.publish()

    def request(self, action='backup', target='', identifier='a'*32):
        return {'action': action, 'target': target, 'request_id': identifier}

    def test_one_atomic_request_duplicate_id_and_competing_click(self):
        request = self.request()
        maintenance.submit(request)
        maintenance.submit(request)
        with self.assertRaisesRegex(ValueError, 'queued'):
            maintenance.submit(self.request(identifier='b'*32))
        self.worker.execute = Mock()
        self.worker.consume()
        self.worker.execute.assert_called_once_with(request)
        maintenance.submit(request)
        self.worker.consume()
        self.worker.execute.assert_called_once()

    def test_github_token_transfer_verifies_before_replacing_the_private_file(self):
        token_path = self.root / 'github-token'
        self.worker.github = {'repository': 'fixture/project', 'token_file': str(token_path)}
        github = Mock()
        send = Mock()

        def transfer(token):
            request = json.dumps({'action': 'github-token', 'token': token}).encode() + b'\n'
            self.worker.transfer(io.BytesIO(request), io.BytesIO(), send)

        initial = 'github_pat_' + 'a' * 40
        rejected = 'github_pat_' + 'b' * 40
        with patch.object(host, 'load_github', return_value=github):
            transfer(initial)
            github.get.assert_called_once_with('https://api.github.com/repos/fixture/project/releases/latest',
                                              initial, 'application/vnd.github+json', 1024 * 1024)
            self.assertEqual(token_path.read_text(encoding='ascii').strip(), initial)
            if os.name != 'nt':
                self.assertEqual(token_path.stat().st_mode & 0o777, 0o600)
            send.assert_called_once_with({'ok': True})
            github.get.side_effect = OSError(rejected)
            with self.assertRaises(ValueError) as error:
                transfer(rejected)
            self.assertNotIn(rejected, str(error.exception))
            self.assertEqual(token_path.read_text(encoding='ascii').strip(), initial)

    def test_github_schedule_persists_and_manual_checks_keep_next_run(self):
        self.worker.github = {'repository': 'fixture/project'}
        self.worker.publish()
        request = self.request('github-schedule', 'daily')
        maintenance.submit(request)
        self.worker.consume()
        self.assertEqual(self.worker.check_status['interval'], 'daily')
        scheduled = self.worker.check_status['next']
        self.assertAlmostEqual(scheduled, time.time() + 86400, delta=5)
        restarted = host.Worker(self.worker.config)
        self.assertEqual(restarted.check_status['next'], scheduled)
        with patch.object(host.importlib.util, 'module_from_spec') as module, \
                patch.object(host.importlib.util, 'spec_from_file_location') as spec:
            spec.return_value.loader = Mock()
            module.return_value.stage.return_value = 'Fixture release is ready'
            module.return_value.stage_viewer.return_value = 'Viewer fixture is ready'
            self.worker.update_check('now')
        self.assertEqual(self.worker.check_status['next'], scheduled)
        self.assertEqual(self.worker.check_status['result'], 'Fixture release is ready')

    def test_viewer_checksum_failure_keeps_previous_download(self):
        source = self.root / 'fixture.exe'
        source.write_bytes(b'MZ fixture')
        self.worker.prepare_viewer('0.2.0', source, host.digest(source))
        installer, version = maintenance.viewer_installer()
        self.assertEqual((installer.read_bytes(), version), (b'MZ fixture', '0.2.0'))
        with self.assertRaisesRegex(ValueError, 'checksum'):
            self.worker.prepare_viewer('0.3.0', source, '0' * 64)
        self.assertEqual(maintenance.viewer_installer(), (installer, '0.2.0'))

    def test_offline_and_interrupted_disable_actions(self):
        value = maintenance.status(); value['heartbeat'] = time.time() - 30
        host.write_json(self.exchange / 'status.json', value)
        with self.assertRaisesRegex(ValueError, 'offline'):
            maintenance.submit(self.request())
        self.worker.operation = {'id':'c'*32, 'state':'interrupted'}
        self.worker.publish()
        with self.assertRaisesRegex(ValueError, 'requires host recovery'):
            maintenance.submit(self.request())

    def test_arbitrary_paths_commands_and_unregistered_ids_rejected(self):
        for action, target in [('shell',''), ('update','../../etc/passwd'), ('restore','unknown'), ('backup','candidate')]:
            with self.subTest(action=action, target=target), self.assertRaises(ValueError):
                maintenance.submit(self.request(action, target))
        with self.assertRaises(ValueError):
            maintenance.submit({**self.request(), 'command':'arbitrary'})

    def test_low_disk_fails_before_host_command(self):
        self.worker.check_space = Mock(side_effect=ValueError('Insufficient free space'))
        self.worker.command = Mock()
        self.worker.refresh_catalog = Mock()
        self.worker.execute(self.request())
        self.worker.command.assert_not_called()
        self.assertEqual(self.worker.operation['state'], 'failed')
        self.assertIn('Insufficient', self.worker.operation['message'])

    def test_native_backup_reserves_one_snapshot_on_destination(self):
        entry = Mock()
        entry.is_file.return_value = True
        entry.is_symlink.return_value = False
        entry.stat.return_value.st_size = 256 * 1024**2
        with patch.object(Path, 'rglob', return_value=[entry]), patch.object(host.shutil, 'disk_usage') as usage:
            usage.return_value.free = 1100 * 1024**2
            self.worker.check_space('backup')
            usage.assert_called_once_with(self.worker.backups)
            with self.assertRaisesRegex(ValueError, 'recovery'):
                self.worker.check_space('update')
            usage.return_value.free = 1000 * 1024**2
            with self.assertRaisesRegex(ValueError, 'backup destination'):
                self.worker.check_space('backup')

    def test_backup_checksum_rejected_before_restore(self):
        archive = self.root / 'backup'; archive.write_text('initial')
        host.write_json(self.worker.backups / 'test.json', {'hashes':{str(archive):host.digest(archive)}})
        archive.write_text('corrupt')
        with self.assertRaisesRegex(ValueError, 'checksum'):
            self.worker.backup_record('test')

    def test_native_backup_download_and_reimport_preserve_verified_identity(self):
        archive = self.worker.backups / 'fixture.tar.gz'
        with tarfile.open(archive, 'w:gz') as backup:
            for name in ('etc/media-wall', 'var/lib/media-wall'):
                member = tarfile.TarInfo(name)
                member.type = tarfile.DIRTYPE
                backup.addfile(member)
            member = tarfile.TarInfo('opt/media-wall/current')
            member.type = tarfile.SYMTYPE
            member.linkname = '/opt/media-wall/releases/fixture'
            backup.addfile(member)
        checksum = Path(str(archive) + '.sha256')
        checksum.write_bytes(f'{host.digest(archive)}  {archive.name}\n'.encode())
        host.write_json(Path(str(archive) + '.pending'), {
            'release': 'fixture', 'created': '2026-11-21T09:38:44+00:00', 'source': 'fixture-host'})
        self.worker.inventory_backups()
        output = io.BytesIO()
        send = Mock()
        self.worker.transfer(io.BytesIO(b'{"action":"download","id":"fixture"}\n'), output, send)
        self.assertIn('fixture-host-fixture-', send.call_args.args[0]['filename'])
        data = output.getvalue()
        self.assertEqual(data, archive.read_bytes())
        archive.unlink()
        checksum.unlink()
        self.worker.refresh_catalog()
        self.assertEqual(self.worker.backup_catalog, [])
        header = json.dumps({'action': 'upload', 'size': len(data)}).encode() + b'\n'
        for invalid in (data[:-1], bytes([data[0] ^ 1]) + data[1:]):
            with self.assertRaises(ValueError):
                self.worker.transfer(io.BytesIO(header + invalid), io.BytesIO(), Mock())
            self.assertFalse(archive.exists())
            self.assertFalse(list(self.worker.backups.glob('*.upload*')))
        self.worker.transfer(io.BytesIO(header + data), io.BytesIO(), send)
        self.assertEqual(send.call_args.args[0]['source'], 'fixture-host')
        self.assertEqual(self.worker.backup_record('fixture')['release'], 'fixture')
        self.assertEqual(self.worker.backup_catalog[0]['id'], 'fixture')

    def test_status_write_retries_windows_sharing_violation(self):
        replace = host.os.replace
        attempts = []
        def busy_once(source, target):
            attempts.append(target)
            if len(attempts) == 1:
                raise PermissionError('Synthetic sharing violation')
            replace(source, target)
        with patch.object(host.os, 'replace', side_effect=busy_once):
            host.write_json(self.root / 'shared.json', {'ok':True})
        self.assertEqual(len(attempts),2)
        self.assertEqual(host.read_json(self.root/'shared.json'),{'ok':True})

    def test_restarted_worker_blocks_interrupted_operation_without_replaying_it(self):
        host.write_json(self.worker.state/'operation.json', {'id':'a'*32,'action':'update','state':'running','stages':[]})
        config=self.root/'worker.json'; host.write_json(config,self.worker.config)
        process=subprocess.Popen([getattr(sys,'_base_executable',sys.executable),str(ROOT/'scripts/maintenance-worker.py'),
                                  '--config',str(config),'run'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            for _ in range(100):
                value=maintenance.status()
                if (value.get('operation') or {}).get('state')=='interrupted': break
                time.sleep(.05)
            self.assertEqual(value['operation']['state'],'interrupted')
            with self.assertRaisesRegex(ValueError,'host recovery'):
                maintenance.submit(self.request(identifier='b'*32))
        finally:
            process.terminate(); process.wait(timeout=5)

    def test_failure_and_recovery_results_and_identity_check(self):
        self.worker.check_space = Mock()
        self.worker.command = Mock(return_value=['synthetic'])
        self.worker.identity = Mock(return_value='old')
        self.worker.refresh_catalog = Mock()
        for output, code, expected in [(['RECOVERY: healthy\n'],1,'failed'), (['RECOVERY: failed\n'],1,'interrupted'), ([],0,'succeeded')]:
            process=Mock(stdout=output, pid=123); process.wait.return_value=code
            with patch.object(host.subprocess, 'Popen', return_value=process):
                self.worker.execute(self.request(identifier=os.urandom(16).hex()))
            self.assertEqual(self.worker.operation['state'],expected)

    def test_api_requires_admin_and_csrf_and_accepts_only_fixed_actions(self):
        store = SettingsStore(self.root / 'data', ROOT / 'config/vm-web.example.yaml', {})
        server = start_preview(0, '127.0.0.1', settings=store)
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        url = f'http://127.0.0.1:{server.server_port}'
        client = build_opener(ProxyHandler({}), HTTPCookieProcessor(http.cookiejar.CookieJar()))
        def call(path, data=None, csrf=None):
            headers={'Content-Type':'application/json'}
            if csrf: headers['X-CSRF-Token']=csrf
            with client.open(Request(url+path, data=json.dumps(data).encode() if data is not None else None, headers=headers)) as response:
                return response.status, response.read()
        with self.assertRaises(HTTPError) as caught: call('/api/maintenance')
        self.assertEqual(caught.exception.code,401)
        with self.assertRaises(HTTPError) as caught: call('/api/maintenance/backup?id=fixture')
        self.assertEqual(caught.exception.code,401)
        source = self.root / 'fixture.exe'
        source.write_bytes(b'MZ fixture')
        self.worker.prepare_viewer('0.2.0', source, host.digest(source))
        with self.assertRaises(HTTPError) as caught: call('/downloads/MediaWallDisplay-Setup.exe')
        self.assertEqual(caught.exception.code, 401)
        _, raw = call('/api/auth/setup', {'username':'fixture-admin','password':'synthetic-test-password'})
        self.assertEqual(call('/downloads/MediaWallDisplay-Setup.exe'), (200, b'MZ fixture'))
        older = self.root / 'old-fixture.exe'
        older.write_bytes(b'MZ previous viewer')
        self.worker.prepare_viewer('0.1.9', older, host.digest(older))
        self.assertEqual(call('/downloads/MediaWallDisplay-Setup.exe?version=0.1.9'), (200, b'MZ previous viewer'))
        self.assertEqual(call('/downloads/MediaWallDisplay-Setup.exe'), (200, b'MZ fixture'))
        with self.assertRaises(HTTPError) as caught: call('/downloads/MediaWallDisplay-Setup.exe?version=999.0.0')
        self.assertEqual(caught.exception.code, 404)
        catalog = json.loads(call('/api/maintenance')[1])
        self.assertEqual(catalog['viewer_version'], '0.2.0')
        self.assertEqual(catalog['viewer_versions'], ['0.2.0', '0.1.9'])
        csrf=json.loads(raw)['csrf']
        with self.assertRaises(HTTPError) as caught: call('/api/maintenance',self.request())
        self.assertEqual(caught.exception.code,403)
        with self.assertRaises(HTTPError) as caught:
            client.open(Request(url+'/api/maintenance/backup', data=b'archive'))
        self.assertEqual(caught.exception.code,403)
        with self.assertRaises(HTTPError) as caught:
            client.open(Request(url+'/api/maintenance/backup?id=fixture',
                                headers={'Host':'lan.example', 'X-Forwarded-Proto':'https'}))
        self.assertEqual(caught.exception.code,403)
        broker = Mock()
        broker.__enter__ = Mock(return_value=broker)
        broker.__exit__ = Mock(return_value=False)
        broker.makefile.return_value = io.BytesIO(b'{"size":7,"filename":"fixture.tar.gz"}\narchive')
        with patch.object(maintenance, 'transfer_socket', return_value=broker):
            self.assertEqual(call('/api/maintenance/backup?id=fixture'), (200, b'archive'))
        broker.makefile.return_value = io.BytesIO(b'{"ready":true}\n{"id":"fixture"}\n')
        with patch.object(maintenance, 'transfer_socket', return_value=broker):
            with client.open(Request(url+'/api/maintenance/backup', data=b'archive',
                                     headers={'X-CSRF-Token':csrf})) as response:
                self.assertEqual(response.status, 201)
                self.assertEqual(json.load(response), {'id':'fixture'})
        self.assertEqual(call('/api/maintenance', self.request(), csrf)[0],202)
        self.assertIn(b'Install update',call('/maintenance')[1])
        # Display-only cookies and a valid CSRF token never grant admin access.
        anonymous=build_opener(ProxyHandler({}))
        with self.assertRaises(HTTPError) as caught:
            anonymous.open(Request(url+'/api/maintenance',data=json.dumps(self.request()).encode(),headers={'Cookie':'wall_fixture=display-token','X-CSRF-Token':csrf,'Content-Type':'application/json'}))
        self.assertEqual(caught.exception.code,401)


if __name__ == '__main__':
    unittest.main()
