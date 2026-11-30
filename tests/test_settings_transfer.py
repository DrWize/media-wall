import io
from tempfile import TemporaryDirectory
import threading
from types import SimpleNamespace
import unittest

from PIL import Image

from service.channel_logos import ChannelLogos
from service.onboarding import progress
from service.settings import SettingsStore
from service.settings_transfer import export_connections, export_settings, import_settings


class SettingsTransferTests(unittest.TestCase):
    def server(self, directory):
        store = SettingsStore(directory)
        store.create_admin('local-admin', 'local-fixture-password')
        return SimpleNamespace(settings=store, channel_logos=ChannelLogos(directory),
                               display_mutation_lock=threading.Lock(), on_apply=None)

    def test_roundtrip_preserves_destination_identity_and_roundtrips_logos(self):
        with TemporaryDirectory() as old_dir, TemporaryDirectory() as new_dir:
            old, new = self.server(old_dir), self.server(new_dir)
            source = old.settings.snapshot()
            source['connections']['home_assistant'].update(url='http://ha.test:8123', token='fixture-only')
            source['onboarding'] = progress(source)
            source['onboarding']['homes'][0]['name'] = 'Test home'
            old.settings.save(source)
            image = io.BytesIO()
            Image.new('RGB', (8, 8), (255, 0, 0)).save(image, 'JPEG')
            old.channel_logos.upload('channel', 'Fixture channel', image.getvalue())
            original = new.settings.snapshot()
            redacted = export_settings(old.settings, old.channel_logos, False)
            self.assertNotIn('admin', redacted['settings'])
            self.assertNotIn('token', redacted['settings']['connections']['home_assistant'])
            preview = import_settings(new, redacted)
            self.assertEqual(preview['logos'], 1)
            self.assertIn('home_assistant', preview['missing_credentials'])
            self.assertEqual(new.settings.snapshot(), original)
            complete = export_settings(old.settings, old.channel_logos, True)
            import_settings(new, complete, apply=True)
            after = new.settings.snapshot()
            self.assertEqual(after['admin'], original['admin'])
            self.assertEqual(after['installation_id'], original['installation_id'])
            self.assertEqual(after['onboarding']['homes'][0]['name'], 'Test home')
            self.assertEqual(after['connections']['home_assistant']['token'], 'fixture-only')
            self.assertEqual(new.channel_logos.public(), old.channel_logos.public())
            import_settings(new, redacted, apply=True)
            self.assertEqual(new.settings.snapshot()['connections']['home_assistant']['token'], 'fixture-only')
            redacted['version'] = 999
            before = new.settings.snapshot()
            with self.assertRaises(ValueError):
                import_settings(new, redacted, apply=True)
            self.assertEqual(new.settings.snapshot(), before)

    def test_api_only_export_and_import_leave_other_settings_intact(self):
        with TemporaryDirectory() as old_dir, TemporaryDirectory() as new_dir:
            old, new = self.server(old_dir), self.server(new_dir)
            source = old.settings.snapshot()
            source['connections']['home_assistant'].update(url='http://ha.test:8123', token='fixture-only')
            old.settings.save(source)
            target = new.settings.snapshot()
            target['connections']['tmdb']['token'] = 'destination-fixture'
            target['onboarding'] = progress(target)
            new.settings.save(target)
            before = new.settings.snapshot()
            document = export_connections(old.settings)
            self.assertEqual(set(document), {'format', 'version', 'connections'})
            self.assertEqual(set(document['connections']), {'home_assistant'})
            self.assertEqual(import_settings(new, document), {'providers': ['home_assistant']})
            self.assertEqual(new.settings.snapshot(), before)
            import_settings(new, document, apply=True)
            after = new.settings.snapshot()
            before['connections']['home_assistant'].update(url='http://ha.test:8123', token='fixture-only')
            self.assertEqual(after, before)
            document['connections']['home_assistant']['client_id'] = 'unexpected'
            with self.assertRaises(ValueError):
                import_settings(new, document, apply=True)
            self.assertEqual(new.settings.snapshot(), after)
