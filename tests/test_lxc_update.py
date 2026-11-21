"""Deployment validation and orchestration tests; never contact a real host."""
import base64
import hashlib
import importlib.util
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))
import lxc_release as release
import lxc_deploy_remote as remote
import lxc_inventory
spec = importlib.util.spec_from_file_location('update_lxc', SCRIPTS / 'update-lxc.py')
local = importlib.util.module_from_spec(spec); spec.loader.exec_module(local)


class LxcUpdateTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.package = self.root / 'fixture.tar.gz'

    def bundle(self, extra=None, manifest_change=None):
        files = {name: b'# synthetic fixture\n' for name in release.REQUIRED}
        manifest = {'project':'media-wall-platform','release_id':'fixture',
                    'files':[{'path':n,'sha256':hashlib.sha256(v).hexdigest()} for n,v in files.items()]}
        if manifest_change: manifest_change(manifest)
        files['release-manifest.json'] = json.dumps(manifest).encode()
        with tarfile.open(self.package,'w:gz') as archive:
            for name, data in files.items():
                member=tarfile.TarInfo('media-wall-platform-fixture/'+name); member.size=len(data)
                archive.addfile(member,io.BytesIO(data))
            if extra: archive.addfile(extra)
        digest=release.checksum(self.package)
        Path(str(self.package)+'.sha256').write_text(digest+'  '+self.package.name+'\n')
        return digest

    def test_package_and_all_manifest_files_verified_before_extraction(self):
        digest=self.bundle()
        record=release.extract(self.package,digest,self.root/'stage')
        self.assertEqual(record['release_id'],'fixture')
        self.assertTrue((self.root/'stage/service/app.py').exists())
        with self.assertRaises(FileExistsError): release.extract(self.package,digest,self.root/'stage')
        self.assertEqual(local.package_record(self.package)[1]['sha256'],digest)

    def test_corruption_missing_files_traversal_links_and_duplicates_rejected(self):
        for name, kind in [('media-wall-platform-fixture/../escape',tarfile.REGTYPE),
                           ('media-wall-platform-fixture/link',tarfile.SYMTYPE),
                           ('media-wall-platform-fixture/service/app.py',tarfile.REGTYPE)]:
            member=tarfile.TarInfo(name); member.type=kind; member.linkname='/etc/passwd'
            digest=self.bundle(extra=member)
            with self.subTest(name=name), self.assertRaises(ValueError): release.validate(self.package,digest)
        digest=self.bundle(manifest_change=lambda m:m['files'].pop())
        with self.assertRaises(ValueError): release.validate(self.package,digest)
        digest=self.bundle()
        self.package.write_bytes(self.package.read_bytes()+b'changed')
        with self.assertRaises(ValueError): release.validate(self.package,digest)

    def test_validate_only_never_uses_ssh_or_remembers_package(self):
        self.bundle()
        with patch.object(local,'STATE',self.root/'state'), patch.object(sys,'argv',['update-lxc.py','--package',str(self.package),'--validate-only']), patch.object(local,'ssh') as ssh:
            self.assertEqual(local.main(),0)
            ssh.assert_not_called()
        self.assertFalse((self.root/'state/selected.json').exists())

    def test_connection_failure_never_starts_remote_job(self):
        digest=self.bundle(); record=release.validate(self.package,digest)
        with patch.object(local,'ssh',side_effect=RuntimeError('connection failed')) as ssh, patch.object(local,'copy') as copy:
            with self.assertRaisesRegex(RuntimeError,'connection failed'):
                local.deploy(self.package,record,{},lambda _:None)
            copy.assert_not_called()
            self.assertEqual(ssh.call_count,1)

    def test_host_job_is_detached_and_failed_recovery_is_not_success(self):
        digest=self.bundle(); record=release.validate(self.package,digest)
        with patch.object(local,'STATE',self.root), patch.object(local,'ssh',side_effect=['','{"installed":"old"}','']) as ssh, patch.object(local,'copy'), patch.object(local,'watch',return_value={'state':'failed','recovered':True}):
            self.assertFalse(local.deploy(self.package,record,{'package':str(self.package)},lambda _:None))
            self.assertEqual(ssh.call_args.args[0],'systemd-run')
            self.assertNotIn('job', json.loads((self.root/'selected.json').read_text()))

    def test_ssh_uses_strict_host_keys_and_configured_target(self):
        with patch.object(local.subprocess,'run',return_value=Mock(returncode=0,stdout='ok',stderr='')) as run:
            local.ssh('python3','a path with spaces')
            args=run.call_args.args[0]
            self.assertIn('StrictHostKeyChecking=yes',args)
            self.assertIn('root@192.168.1.97',args)
            self.assertEqual(args[-1],"python3 'a path with spaces'")

    def test_guest_preflight_error_is_distinct_from_ssh_connection_failure(self):
        for code, message in ((1, 'Guest command failed'), (255, 'SSH connection failed')):
            with self.subTest(code=code), patch.object(local.subprocess, 'run',
                    return_value=Mock(returncode=code, stderr='synthetic failure')):
                with self.assertRaisesRegex(RuntimeError, message + '.*synthetic failure'):
                    local.ssh('true')

    def test_saved_address_is_used_for_ssh_and_scp(self):
        with patch.object(local, 'ADDRESS', local.DEFAULT_ADDRESS), patch.object(local, 'STATE', self.root), \
                patch.object(local.subprocess, 'run', return_value=Mock(returncode=0, stdout='ok', stderr='')) as run:
            with patch.object(sys, 'argv', ['update-lxc.py', '--set-address=[2001:db8::20]']):
                self.assertEqual(local.main(), 0)
                run.assert_not_called()
            local.ADDRESS = local.DEFAULT_ADDRESS
            with patch.object(sys, 'argv', ['update-lxc.py', '--list']), patch.object(local, 'show_versions'):
                self.assertEqual(local.main(), 0)
            local.ssh('true')
            self.assertIn('root@2001:db8::20', run.call_args.args[0])
            local.copy(self.package, '/tmp/package')
            self.assertEqual(run.call_args.args[0][-1], 'root@[2001:db8::20]:/tmp/package')

    def test_address_validation(self):
        self.assertEqual(local.validated_address('Media-Wall.example'), 'media-wall.example')
        for address in ('-F', 'root@host', 'http://host', 'host:22', '999.0.0.1', 'bad host', '[host]'):
            with self.subTest(address=address), self.assertRaises(ValueError):
                local.validated_address(address)

    def test_failed_maintenance_bootstrap_reports_separately_from_application(self):
        for relative in ('scripts/install-maintenance.py', 'service/maintenance.py'):
            path = self.root / relative
            path.parent.mkdir(exist_ok=True)
            path.touch()
        result = {'state': 'succeeded'}
        with patch.object(remote, 'CURRENT', self.root), patch.object(remote, 'WORKER_ROOT', self.root / 'worker'), \
                patch.object(remote, 'execute', side_effect=RuntimeError('synthetic installer failure')) as execute:
            remote.connect_maintenance(self.root, result, 'fixture')
        self.assertEqual(result['state'], 'succeeded')
        self.assertIn('synthetic installer failure', result['maintenance'])
        self.assertEqual(execute.call_args.args[0][-4:], ['--backend', 'native', '--url', remote.URL])


    def test_address_change_does_not_reattach_or_overwrite_legacy_job(self):
        saved = {'job': 'previous-job'}
        local.write_json(self.root / 'selected.json', saved)
        local.write_json(self.root / 'address.json', {'address': 'media-wall.example'})
        with patch.object(local, 'ADDRESS', local.DEFAULT_ADDRESS), patch.object(local, 'STATE', self.root), \
                patch.object(sys, 'argv', ['update-lxc.py']), patch.object(local, 'ssh') as ssh:
            self.assertEqual(local.main(), 1)
            ssh.assert_not_called()
        self.assertEqual(json.loads((self.root / 'selected.json').read_text()), saved)

    def test_resumed_failed_job_exits_before_starting_another_operation(self):
        for recovered in (True, False):
            with self.subTest(recovered=recovered):
                selected = self.root / 'selected.json'
                local.write_json(selected, {'job': 'previous-job'})
                outcome = {'state': 'failed', 'recovered': recovered, 'activation_started': True}
                with patch.object(local, 'STATE', self.root), patch.object(local, 'watch', return_value=outcome), \
                        patch.object(sys, 'argv', ['update-lxc.py', '--package', str(self.package)]), \
                        patch.object(local, 'package_record') as package_record:
                    self.assertEqual(local.main(), 1)
                    package_record.assert_not_called()
                self.assertEqual('job' in json.loads(selected.read_text()), not recovered)

    def test_status_reads_final_result_after_systemd_reports_exit(self):
        job = self.root / 'jobs' / 'fixture'
        job.mkdir(parents=True)
        result = job / 'result.json'
        remote.save(result, {'state': 'running'})
        (job / 'output.log').write_bytes(b'Health verified\n')

        def systemctl(*args, **kwargs):
            remote.save(result, {'state': 'succeeded'})
            return Mock(returncode=3)

        with patch.object(remote, 'BASE', self.root), patch.object(remote.os, 'umask'), \
                patch.object(sys, 'argv', ['remote', 'status', '--job', job.name, '--log-offset', '0']), \
                patch.object(remote.subprocess, 'run', side_effect=systemctl), patch('builtins.print') as output:
            remote.main()
        payload = json.loads(output.call_args.args[0])
        self.assertEqual(payload['state'], 'succeeded')
        self.assertEqual(payload['log_stream'], 1)
        self.assertEqual(base64.b64decode(payload['log_chunk']['data']), b'Health verified\n')

    def test_status_log_chunks_and_recent_replay(self):
        log = self.root / 'output.log'
        self.assertEqual(remote.read_job_log(log, -1), {'data': '', 'offset': 0, 'more': False})
        content = b'older line\n' * 5000 + b'Latest output\n'
        log.write_bytes(content)
        offset, chunks = 0, []
        while True:
            chunk = remote.read_job_log(log, offset)
            data = base64.b64decode(chunk['data'])
            self.assertLessEqual(len(data), remote.LOG_CHUNK_BYTES)
            self.assertEqual(chunk['offset'], offset + len(data))
            chunks.append(data)
            offset = chunk['offset']
            if not chunk['more']:
                break
        self.assertEqual(b''.join(chunks), content)
        excerpt = remote.read_job_log(log, -1)
        recent = base64.b64decode(excerpt['data'])
        self.assertLessEqual(len(recent), remote.LOG_REPLAY_BYTES)
        self.assertTrue(recent.startswith(b'older line\n'))
        self.assertTrue(recent.endswith(b'Latest output\n'))
        with log.open('ab') as stream:
            stream.write(b'After reconnect\n')
        follow = remote.read_job_log(log, excerpt['offset'])
        self.assertEqual(base64.b64decode(follow['data']), b'After reconnect\n')

    def test_watch_streams_output_and_drains_before_failed_result(self):
        replies = [
            {'state': 'running', 'stage': 'Testing', 'log_stream': 1},
            {'state': 'running', 'stage': 'Testing', 'log_chunk': self.log_chunk(b'test \xc3', 6)},
            {'state': 'failed', 'stage': 'Tests failed', 'log_chunk': self.log_chunk(b'\xa9\x1b\x07 ok\n', 13, more=True)},
            {'state': 'failed', 'stage': 'Tests failed', 'log_chunk': self.log_chunk(b'Last error', 23)},
        ]
        output = io.StringIO()
        with patch.object(local, 'ssh', side_effect=[json.dumps(reply) for reply in replies]) as ssh, \
                patch.object(local.time, 'sleep'), redirect_stdout(output):
            result = local.watch('fixture', print)
        self.assertEqual(result['state'], 'failed')
        self.assertIn('test é ok\nLast error\nTests failed\nHost log:', output.getvalue())
        self.assertNotIn('\x1b', output.getvalue())
        self.assertNotIn('\x07', output.getvalue())
        self.assertEqual([call.args[-2:] for call in ssh.call_args_list[1:]],
                         [('--log-offset', 0), ('--log-offset', 6), ('--log-offset', 13)])

    def test_watch_resume_and_legacy_host(self):
        finished = {'state': 'succeeded', 'stage': 'Done'}
        output = io.StringIO()
        with patch.object(local, 'ssh', side_effect=[
            json.dumps({**finished, 'log_stream': 1}),
            json.dumps({**finished, 'log_chunk': self.log_chunk(b'Recent line\n', 500)}),
        ]) as ssh, redirect_stdout(output):
            local.watch('fixture', print, resume=True)
        self.assertEqual(ssh.call_args.args[-2:], ('--log-offset', -1))
        self.assertTrue(output.getvalue().startswith('Recent line\nDone\n'))

        with patch.object(local, 'ssh', return_value=json.dumps(finished)) as ssh, redirect_stdout(io.StringIO()):
            self.assertEqual(local.watch('fixture', print, resume=True), finished)
        ssh.assert_called_once()
        self.assertEqual(ssh.call_args.args[-3:], ('status', '--job', 'fixture'))

    def test_watch_reports_elapsed_time_when_output_is_quiet(self):
        running = json.dumps({'state': 'running', 'stage': 'Testing'})
        done = json.dumps({'state': 'succeeded', 'stage': 'Done'})
        log = Mock()
        clock = Mock(return_value=0)
        def advance(_):
            clock.return_value += 31
        with patch.object(local, 'ssh', side_effect=[running, running, done]), \
                patch.object(local.time, 'monotonic', clock), patch.object(local.time, 'sleep', side_effect=advance):
            local.watch('fixture', log)
        log.assert_any_call('Still working: Testing (0:31 elapsed)')

    @staticmethod
    def log_chunk(data, offset, more=False):
        return {'data': base64.b64encode(data).decode('ascii'), 'offset': offset, 'more': more}

    def test_menu_routes_previous_release_to_matching_snapshot(self):
        packages=[{'action':'install','release':name} for name in ('current','old','new')]
        snapshot={'id':'snapshot-old','release':'old','created':'2026-11-20','sha256':'a'*64}
        choices=local.version_choices(packages,{'installed':'current','backups':[snapshot]})
        self.assertEqual([(item['action'],item['release']) for item in choices],[('install','new'),('restore','old')])

    def test_menu_excludes_unverified_staged_release_and_digest_mismatch(self):
        packages = [{'action': 'install', 'release': name, 'sha256': 'a' * 64}
                    for name in ('partial', 'mismatch', 'verified', 'new')]
        inventory = {'installed': 'current', 'backups': [],
                     'staged': {'partial': None, 'mismatch': 'b' * 64, 'verified': 'a' * 64}}
        self.assertEqual([item['release'] for item in local.version_choices(packages, inventory)],
                         ['verified', 'new'])

    def test_installed_manifest_reports_missing_file_and_accepts_exact_copy(self):
        staged = self.root / 'fixture'
        (staged / '.venv/bin').mkdir(parents=True)
        (staged / '.venv/bin/python').touch()
        data = b'# roadmap\n'
        files = {'TODO.md': hashlib.sha256(data).hexdigest()}
        record = {'release_id': 'fixture', 'files': files}
        with patch.object(remote, 'RELEASES', self.root):
            with self.assertRaisesRegex(ValueError, 'TODO.md'):
                remote.installed_files(record)
            (staged / 'TODO.md').write_bytes(data)
            self.assertEqual(remote.installed_files(record), files)

    def test_no_arguments_open_menu_and_cancel_never_deploys(self):
        with patch.object(local,'STATE',self.root/'state'), patch.object(sys,'argv',['update-lxc.py']), patch.object(local,'show_versions',return_value=None) as menu, patch.object(local,'deploy') as deploy, patch.object(local,'restore') as restore:
            self.assertEqual(local.main(),0)
            menu.assert_called_once_with(); deploy.assert_not_called(); restore.assert_not_called()

    def test_menu_rejects_invalid_number_and_requires_explicit_choice(self):
        package={'action':'install','release':'new','package':'new.tar.gz','sha256':'a'*64}
        with patch.object(local,'package_catalog',return_value=([package],[])), patch.object(local,'host_inventory',return_value={'installed':'old','backups':[]}), patch('builtins.input',side_effect=['','9','1']):
            self.assertEqual(local.show_versions(),package)

    def test_release_descriptions_are_display_only(self):
        catalog = self.root / 'release-descriptions.json'
        catalog.write_text(json.dumps({'new': 'Menu fixes', 'current': 'Setup fixes', 'recent': 'Backup fixes'}),
                           encoding='utf-8')
        package = {'action': 'install', 'release': 'new', 'package': 'new.tar.gz'}
        older = {'action': 'install', 'release': 'older', 'package': 'older.tar.gz'}
        backup = {'action': 'restore', 'release': 'recent', 'id': 'backup-1', 'created': '2026-11-21T09:00:00+00:00'}
        inventory = {'installed': 'current', 'backups': [backup]}
        with patch.object(local, 'RELEASE_DESCRIPTIONS', catalog), \
                patch.object(local, 'package_catalog', return_value=([package, older], [])), \
                patch.object(local, 'host_inventory', return_value=inventory) as host:
            listing = io.StringIO()
            with redirect_stdout(listing):
                local.show_versions(choose=False)
            output = listing.getvalue()
            self.assertIn('Installed: current — Setup fixes', output)
            self.assertIn('Install new — Menu fixes - new.tar.gz', output)
            self.assertIn('Install older - older.tar.gz', output)
            self.assertIn('Restore recent — Backup fixes - snapshot 2026-11-21 09:00 UTC', output)
            self.assertIn('Backup ID: backup-1', output)

            for index, expected in enumerate((package, older, backup), 1):
                with redirect_stdout(io.StringIO()), patch('builtins.input', return_value=str(index)):
                    self.assertEqual(local.show_versions(), expected)

            host.reset_mock()
            listing = io.StringIO()
            with redirect_stdout(listing):
                local.show_versions(choose=False, validate_only=True)
            self.assertIn('Validate new — Menu fixes - new.tar.gz', listing.getvalue())
            self.assertIn('Validate older - older.tar.gz', listing.getvalue())
            host.assert_not_called()

    def test_restore_helpers_are_normalized_to_linux_line_endings(self):
        source=self.root/'helper.sh';source.write_bytes(b'#!/bin/bash\r\necho fixture\r\n')
        with patch.object(local,'STATE',self.root/'state'), patch.object(local,'copy') as copy:
            local.copy_helper(source,'/private/helper.sh','job')
            staged=copy.call_args.args[0]
            self.assertEqual(staged.read_bytes(),b'#!/bin/bash\necho fixture\n')

    def test_backup_inventory_labels_release_without_extracting_data(self):
        archive=self.root/'snapshot.tar.gz'
        with tarfile.open(archive,'w:gz') as saved:
            member=tarfile.TarInfo('opt/media-wall/current');member.type=tarfile.SYMTYPE
            member.linkname='/opt/media-wall/releases/old';saved.addfile(member)
        digest=release.checksum(archive)
        Path(str(archive)+'.sha256').write_text(digest+'  '+archive.name+'\n')
        with patch.object(lxc_inventory,'BACKUPS',self.root):
            info=lxc_inventory.backup_info(archive)
        self.assertEqual(info['release'],'old');self.assertEqual(info['sha256'],digest)


@unittest.skipIf(sys.platform == 'win32','Linux host locking and symlink fixture; exercised in Docker')
class RemoteJobTests(unittest.TestCase):
    bundle = LxcUpdateTests.bundle

    def setUp(self):
        LxcUpdateTests.setUp(self)
        self.releases=self.root/'releases'; self.releases.mkdir()
        old=self.releases/'old'; old.mkdir()
        self.current=self.root/'current'; self.current.symlink_to(old)
        self.job=self.root/'jobs'/'fixture-job'; self.job.mkdir(parents=True)
        self.bundle()
        self.package.replace(self.job/'package.tar.gz')
        self.digest=release.checksum(self.job/'package.tar.gz')
        self.stack=[]
        for name,value in [('BASE',self.root),('RELEASES',self.releases),('CURRENT',self.current),
                           ('LOCK',self.root/'deploy.lock'),('BACKUPS',self.root/'backups')]:
            p=patch.object(remote,name,value);p.start();self.addCleanup(p.stop)
        p=patch.object(remote,'preflight',return_value='old');p.start();self.addCleanup(p.stop)
        p=patch.object(remote,'installed_files',return_value={});p.start();self.addCleanup(p.stop)
        p=patch.object(remote,'version_tuple',return_value=None);p.start();self.addCleanup(p.stop)
        p=patch.object(remote.lxc_inventory,'inventory',return_value={'installed':'old','backups':[]});p.start();self.addCleanup(p.stop)
        p=patch.object(remote,'check_health');p.start();self.health=p;self.addCleanup(p.stop)

    def test_successful_staging_activation_and_receipt(self):
        def execute(command,job):
            if command[1].endswith('upgrade.sh'):
                target=self.releases/'fixture'; target.mkdir()
                self.current.unlink();self.current.symlink_to(target)
        with patch.object(remote,'execute',side_effect=execute):remote.run_job(self.job,self.digest)
        result=json.loads((self.job/'result.json').read_text())
        self.assertEqual(result['state'],'succeeded')
        self.assertTrue((self.root/'releases/fixture.json').exists())

    def test_failed_upgrade_reports_recovery_and_non_success(self):
        def execute(command,job):
            if command[1].endswith('upgrade.sh'):
                (job/'output.log').write_text('RECOVERY: healthy\n')
                raise RuntimeError('synthetic failed activation')
        with patch.object(remote,'execute',side_effect=execute):remote.run_job(self.job,self.digest)
        result=json.loads((self.job/'result.json').read_text())
        self.assertEqual(result['state'],'failed');self.assertTrue(result['recovered'])

    def test_installed_release_with_matching_receipt_is_a_noop(self):
        target=self.releases/'fixture';target.mkdir()
        self.current.unlink();self.current.symlink_to(target)
        (self.root/'releases/fixture.json').write_text(json.dumps({'sha256':self.digest}))
        with patch.object(remote,'preflight',return_value='fixture'), patch.object(remote,'execute') as execute:
            remote.run_job(self.job,self.digest)
            execute.assert_not_called()
        self.assertEqual(json.loads((self.job/'result.json').read_text())['state'],'succeeded')

    def test_post_activation_health_failure_restores_backup(self):
        commands=[]
        def execute(command,job):
            commands.append(command)
            if command[1].endswith('upgrade.sh'):
                target=self.releases/'fixture';target.mkdir()
                self.current.unlink();self.current.symlink_to(target)
        with patch.object(remote,'execute',side_effect=execute), patch.object(remote,'check_health',side_effect=RuntimeError('health failure')):
            remote.run_job(self.job,self.digest)
        result=json.loads((self.job/'result.json').read_text())
        self.assertEqual(result['state'],'failed');self.assertTrue(result['recovered'])
        self.assertTrue(any(command[1].endswith('rollback.sh') for command in commands))

    def test_installing_previous_release_requires_snapshot_restore(self):
        with patch.object(remote.lxc_inventory,'inventory',return_value={'backups':[{'release':'fixture'}]}), patch.object(remote,'execute') as execute:
            remote.run_job(self.job,self.digest)
        execute.assert_not_called()
        result=json.loads((self.job/'result.json').read_text())
        self.assertEqual(result['state'],'failed');self.assertIn('Select Restore',result['stage'])

    def test_lower_application_version_is_not_installed_over_newer_data(self):
        with patch.object(remote,'version_tuple',side_effect=[(1,2,0),(1,3,0)]), patch.object(remote,'execute') as execute:
            remote.run_job(self.job,self.digest)
        execute.assert_not_called()
        self.assertIn('older application version',json.loads((self.job/'result.json').read_text())['stage'])

    def test_restore_checks_checksum_and_preserves_a_safety_backup(self):
        backups=self.root/'backups';backups.mkdir()
        archive=backups/'snapshot.tar.gz';archive.write_bytes(b'synthetic complete backup')
        digest=release.checksum(archive)
        info={'release':'old','sha256':digest}
        with patch.object(remote.lxc_inventory,'backup_info',return_value=info), patch.object(remote,'execute') as execute:
            remote.restore_job(self.job,'snapshot',digest)
        result=json.loads((self.job/'result.json').read_text())
        self.assertEqual(result['state'],'succeeded')
        rollback=next(call.args[0] for call in execute.call_args_list if call.args[0][0]=='bash')
        self.assertEqual(rollback[2],str(archive));self.assertIn('before-restore-',rollback[3])
        with patch.object(remote.lxc_inventory,'backup_info',return_value=info), patch.object(remote,'execute') as execute:
            remote.restore_job(self.job,'snapshot','0'*64)
            execute.assert_not_called()
        self.assertEqual(json.loads((self.job/'result.json').read_text())['state'],'failed')


if __name__ == '__main__':
    unittest.main()
