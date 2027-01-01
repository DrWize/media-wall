from tests.fixtures import legacy_store
import http.cookiejar
import io
import json
import tempfile
import unittest
from unittest.mock import Mock, patch
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPCookieProcessor, Request, urlopen

from PIL import Image
import requests

from service.providers import MetadataEnricher, _plex_metadata, plex_session_match, unique_tmdb_match
from service.settings import SettingsStore
from service.state import LiveState
from service.web import _test_connection, start_preview


ROOT = Path(__file__).resolve().parents[1]


class SettingsTests(unittest.TestCase):
    def test_legacy_migration_secret_redaction_and_persistence(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = SettingsStore(temporary, ROOT/'config/display-service.example.yaml', {
                'HA_TOKEN': 'ha-secret', 'MQTT_USERNAME': 'wall-user', 'MQTT_PASSWORD': 'mqtt-secret'})
            self.assertEqual(store.effective_config()['home_assistant']['token'], 'ha-secret')
            public = json.dumps(store.public())
            self.assertNotIn('ha-secret', public)
            self.assertNotIn('mqtt-secret', public)
            self.assertTrue(store.public()['connections']['home_assistant']['token_configured'])
            self.assertTrue(list((Path(temporary)/'backups').glob('legacy-config-*.yaml')))
            store.create_admin('admin', 'correct horse battery')
            reopened = legacy_store(temporary)
            self.assertTrue(reopened.verify_admin('admin', 'correct horse battery'))

    def test_blank_secret_replacements_preserve_values_and_invalid_save_rolls_back(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = SettingsStore(temporary, ROOT/'config/display-service.example.yaml', {
                'HA_TOKEN': 'ha-secret', 'MQTT_USERNAME': 'user', 'MQTT_PASSWORD': 'mqtt-secret'})
            before = store.snapshot()
            store.update_from_public({'connections': {'home_assistant': {'token': ''}, 'mqtt': {'password': ''}}})
            self.assertEqual(store.snapshot()['connections']['home_assistant']['token'], 'ha-secret')
            self.assertEqual(store.snapshot()['connections']['mqtt']['password'], 'mqtt-secret')
            stable = store.snapshot()
            with self.assertRaises(ValueError):
                store.update_from_public({'source': {'entity': '../invalid'}})
            self.assertEqual(store.snapshot(), stable)
            self.assertNotEqual(before.get('admin'), {'unexpected': True})

    def test_mqtt_connection_accepts_paho_v2_reason_code(self):
        class SuccessReason:
            def __eq__(self, other):
                return other == 0

            def __int__(self):
                raise TypeError('Paho v2 ReasonCode is not integer-coercible')

        class Client:
            on_connect = None

            def username_pw_set(self, username, password):
                pass

            def connect(self, host, port, keepalive):
                pass

            def loop_start(self):
                self.on_connect(self, None, None, SuccessReason(), None)

            def disconnect(self):
                pass

            def loop_stop(self):
                pass

        settings = {'connections': {'mqtt': {
            'host': 'broker.test', 'port': 1883, 'username': 'user', 'password': 'secret'}}}
        with patch('service.web.mqtt.Client', return_value=Client()):
            _test_connection(settings, 'mqtt')


class AuthenticatedWebTests(unittest.TestCase):
    def test_project_footer_uses_version_and_build_metadata(self):
        from service.version import VERSION, build_date
        self.setup_admin()
        with patch('service.web.BUILD_DATE', '2026-10-13 01:30 CEST'):
            for page in ('/admin', '/setup'):
                html = self.request(page)[0].decode('utf-8')
                self.assertIn('DrWize &middot; ', html)
                self.assertIn('Version ' + VERSION, html)
                self.assertIn('Built 2026-10-13 01:30 CEST', html)
                footer = html.split('<footer class="project-footer">')[1].split('</footer>')[0]
                self.assertNotIn('&quot;', footer)
                self.assertEqual(footer.count('project-name'), 1)
                self.assertIn('class="project-github"', footer)
                self.assertIn('aria-hidden="true"', footer)
                self.assertIn('rel="noopener noreferrer"', footer)
                self.assertIn('href="/project-footer.css"', html)
                self.assertNotIn('{{PROJECT_', html)
                self.assertIn('https://github.com/DrWize/media-wall', html)
        css, response = self.request('/project-footer.css')
        self.assertEqual(response.headers.get_content_type(), 'text/css')
        self.assertIn(b'.project-github:focus-visible', css)
        with patch('service.web.BUILD_DATE', 'unavailable'):
            self.assertIn('Built unavailable', self.request('/admin')[0].decode('utf-8'))
        for timestamp, local in (
            ('2026-10-12T23:30:00+00:00', '2026-10-13 01:30 CEST'),
            ('2026-11-21T13:30:00Z', '2026-11-21 14:30 CET'),
            ('2026-11-21T13:30:00', 'unavailable'),
        ):
            with self.subTest(timestamp=timestamp), patch(
                'service.version.Path.read_text', return_value=json.dumps({'built_at': timestamp})
            ):
                self.assertEqual(build_date(), local)
        with patch('service.version.Path.read_text', side_effect=FileNotFoundError):
            self.assertEqual(build_date(), 'unavailable')

    def test_weather_discovery_is_admin_only_and_preserves_settings(self):
        path = '/api/settings/weather-entities'
        with patch('service.web.requests.get') as get:
            with self.assertRaises(HTTPError) as error:
                self.request(path)
            self.assertEqual(error.exception.code, 401)
            display = self.store.snapshot()['displays'][0]
            with self.assertRaises(HTTPError) as error:
                urlopen(Request(self.url + path, headers={'Cookie': 'wall_' + display['id'] + '=' + display['web_token']}))
            self.assertEqual(error.exception.code, 401)
            get.assert_not_called()
        self.setup_admin()
        before = self.store.snapshot()
        with patch('service.web.requests.get') as get:
            get.return_value.json.return_value = [
                {'entity_id': 'weather.offline', 'state': 'unavailable'},
                {'entity_id': 'media_player.tv', 'state': 'playing'},
                {'entity_id': 'weather.home', 'state': 'sunny', 'attributes': {'friendly_name': 'Home'}}]
            data = json.loads(self.request(path)[0])
            self.assertEqual(data['weather'], [
                {'entity': 'weather.home', 'label': 'Home', 'available': True},
                {'entity': 'weather.offline', 'label': 'weather.offline', 'available': False}])
            self.assertEqual(get.call_args.kwargs['headers'], {'Authorization': 'Bearer ha-secret'})
            get.return_value.json.return_value = []
            self.assertEqual(json.loads(self.request(path)[0]), {'weather': []})
            get.side_effect = requests.ConnectionError('ha-secret')
            with self.assertRaises(HTTPError) as error:
                self.request(path)
            self.assertEqual(error.exception.code, 502)
            self.assertNotIn('ha-secret', error.exception.read().decode())
        self.assertEqual(self.store.snapshot(), before)

    def test_settings_backup_requires_admin_csrf_and_current_password(self):
        path = '/api/settings/backup'
        with self.assertRaises(HTTPError) as error:
            self.request(path, {'current_password': 'long secure password'})
        self.assertEqual(error.exception.code, 401)
        csrf = self.setup_admin()
        before = self.store.snapshot()
        with self.assertRaises(HTTPError) as error:
            self.request(path, {'current_password': 'long secure password'})
        self.assertEqual(error.exception.code, 403)
        for password in ('incorrect', None, ['invalid']):
            with self.assertRaises(HTTPError) as error:
                self.request(path, {'current_password': password}, csrf)
            self.assertEqual(error.exception.code, 403)
        self.assertEqual(self.store.snapshot(), before)
        self.assertTrue(json.loads(self.request('/api/auth/status')[0])['authenticated'])

    def test_settings_backup_download_is_complete_private_and_read_only(self):
        csrf = self.setup_admin()
        configured = self.store.snapshot()
        configured['onboarding']['completed'] = True
        self.store.save(configured)
        self.store.update_from_public({'connections': {'tmdb': {'token': 'tmdb-backup-fixture'},
                                                      'plex': {'token': 'plex-backup-fixture'}}})
        before = self.store.snapshot()
        backup_files = list(self.store.backup_dir.iterdir())
        body, response = self.request('/api/settings/backup', {'current_password': 'long secure password'}, csrf)
        document = json.loads(body)
        self.assertEqual(document['format'], 'media-wall-settings')
        self.assertEqual(document['backup_version'], 1)
        self.assertTrue(document['application_version'])
        self.assertTrue(document['created_at'])
        self.assertEqual(document['settings'], before)
        self.assertEqual(document['settings']['connections']['home_assistant']['token'], 'ha-secret')
        self.assertEqual(document['settings']['connections']['mqtt']['password'], 'mqtt-secret')
        self.assertEqual(document['settings']['connections']['tmdb']['token'], 'tmdb-backup-fixture')
        self.assertEqual(document['settings']['connections']['plex']['token'], 'plex-backup-fixture')
        self.assertEqual(document['settings']['admin']['password_hash'], before['admin']['password_hash'])
        self.assertEqual(document['settings']['displays'][0]['web_token'], before['displays'][0]['web_token'])
        self.assertNotIn('long secure password', body.decode())
        self.assertNotIn('sessions', document)
        self.assertRegex(response.headers['Content-Disposition'], r'^attachment; filename="media-wall-settings-[0-9-]+\.json"$')
        self.assertEqual(response.headers['Cache-Control'], 'no-store')
        self.assertEqual(response.headers.get_content_type(), 'application/json')
        self.assertEqual(self.store.snapshot(), before)
        self.assertEqual(list(self.store.backup_dir.iterdir()), backup_files)
        public = self.request('/api/settings')[0].decode()
        for secret in ('ha-secret', 'mqtt-secret', 'tmdb-backup-fixture', 'plex-backup-fixture', before['admin']['password_hash'], before['displays'][0]['web_token']):
            self.assertNotIn(secret, public)
        page = self.request('/admin')[0].decode()
        self.assertIn('Download settings backup', page)
        self.assertNotIn('ha-secret', page)

    def test_wall_access_and_logo_key_revocation(self):
        self.setup_admin()
        display = self.store.snapshot()['displays'][0]
        cookie = 'wall_' + display['id'] + '=' + display['web_token']
        with urlopen(Request(self.url + '/admin', headers={'Cookie': cookie})) as response:
            self.assertEqual(response.url, self.url + '/login')
        for path in ('/api/playback-history', '/api/admin/api-keys', '/api/channel-logos/remove'):
            with self.subTest(path=path), self.assertRaises(HTTPError) as error:
                urlopen(Request(self.url + path, headers={'Cookie': cookie},
                                data=b'{}' if path.endswith('/remove') else None))
            self.assertIn(error.exception.code, (401, 403))
        key = self.server.logo_api_keys.create('fixture', 1)
        request = Request(self.url + '/api/channel-logos',
                          headers={'Authorization': 'Bearer ' + key['token']})
        with urlopen(request) as response:
            self.assertEqual(response.status, 200)
        self.server.logo_api_keys.revoke(key['id'])
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code, 401)

    def test_settings_backup_rejects_display_only_access_and_omits_setup_code(self):
        csrf = self.setup_admin()
        display = self.store.snapshot()['displays'][0]
        request = Request(self.url + '/api/settings/backup', data=b'{"current_password":"long secure password"}',
                          headers={'Content-Type': 'application/json', 'X-CSRF-Token': csrf,
                                   'Cookie': 'wall_' + display['id'] + '=' + display['web_token']})
        with self.assertRaises(HTTPError) as error:
            urlopen(request)
        self.assertEqual(error.exception.code, 401)
        candidate = self.store.snapshot()
        candidate['setup_code_hash'] = 'transient-setup-code-fixture'
        self.store.save(candidate)
        before = self.store.snapshot()
        document = json.loads(self.request('/api/settings/backup', {'current_password': 'long secure password'}, csrf)[0])
        self.assertNotIn('setup_code_hash', document['settings'])
        self.assertEqual(self.store.snapshot(), before)

    def test_reboot_and_restart_require_admin_csrf_and_saved_esp32(self):
        from unittest.mock import Mock
        reboot=Mock();restart=Mock();self.server.on_reboot=reboot;self.server.on_apply=restart
        display=self.store.public()['displays'][0]
        reboot_path='/api/displays/'+display['id']+'/reboot'
        for path in (reboot_path,'/api/service/restart'):
            with self.assertRaises(HTTPError):self.request(path)
        reboot.assert_not_called();restart.assert_not_called()
        for path in (reboot_path,'/api/service/restart'):
            with self.assertRaises(HTTPError) as error:self.request(path,{})
            self.assertEqual(error.exception.code,401)
        csrf=self.setup_admin();before=self.store.snapshot()
        for path in (reboot_path,'/api/service/restart'):
            with self.assertRaises(HTTPError) as error:self.request(path,{})
            self.assertEqual(error.exception.code,403)
        reboot.assert_not_called();restart.assert_not_called()
        self.assertEqual(self.request(reboot_path,{},csrf)[1].status,202)
        reboot.assert_called_once_with(display['id'])
        self.assertEqual(self.request('/api/service/restart',{},csrf)[1].status,202)
        restart.assert_called_once_with()
        self.assertEqual(self.store.snapshot(),before)
        for display_id in ('missing',):
            with self.assertRaises(HTTPError) as error:self.request('/api/displays/'+display_id+'/reboot',{},csrf)
            self.assertEqual(error.exception.code,400)
        self.store.update_from_public({'displays':[{'type':'web','name':'Browser','source_ids':None}]})
        web_id=self.store.public()['displays'][0]['id']
        with self.assertRaises(HTTPError) as error:self.request('/api/displays/'+web_id+'/reboot',{},csrf)
        self.assertEqual(error.exception.code,400)
        self.server.on_apply=None
        with self.assertRaises(HTTPError) as error:self.request('/api/service/restart',{},csrf)
        self.assertEqual(error.exception.code,503)

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.store = SettingsStore(self.temporary.name, ROOT/'config/display-service.example.yaml', {
            'HA_TOKEN': 'ha-secret', 'MQTT_USERNAME': 'user', 'MQTT_PASSWORD': 'mqtt-secret'})
        self.state = LiveState()
        self.state.update([{'id':'live-one','label':'Living room','title':'Current film','subtitle':'Playing',
                            'artwork_provider':'TMDB','tmdb_url':'https://www.themoviedb.org/movie/7',
                            'artwork_public_url':'https://image.tmdb.org/t/p/original/poster.jpg',
                            'ha_image':'/api/media_player_proxy/secret',
                            'image_candidates':[{'url':'http://plex.test/art?token=secret'}]}])
        self.state.put_artwork('live-one', Image.new('RGB', (320, 480), 'purple'))
        self.server = start_preview(0, '127.0.0.1', settings=self.store, live_state=self.state)
        self.url = 'http://127.0.0.1:' + str(self.server.server_port)
        self.opener = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))

    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.temporary.cleanup()

    def request(self, path, data=None, csrf=None):
        headers = {}
        if data is not None:
            headers['Content-Type'] = 'application/json'
        if csrf:
            headers['X-CSRF-Token'] = csrf
        request = Request(self.url+path, data=json.dumps(data).encode() if data is not None else None, headers=headers)
        with self.opener.open(request) as response:
            return response.read(), response

    def test_web_display_setup_links_and_access_isolation(self):
        csrf = self.setup_admin()
        source_id = self.store.public()['sources'][0]['id']
        self.state.update([{'id': source_id, 'title': 'Film'}, {'id': 'excluded', 'title': 'Other'}])
        self.state.put_artwork(source_id, Image.new('RGB', (320, 480), 'purple'))
        payload = {'displays': [{'name': 'iPad', 'type': 'web', 'source_ids': [source_id]}],
                   'connections': {'mqtt': {'host': ''}}}
        with patch('service.web.requests.get') as get, patch('service.web._test_connection') as test:
            self.request('/api/settings', payload, csrf)
            get.assert_not_called()
            self.assertFalse(any(call.args[1] == 'mqtt' for call in test.call_args_list))
        display = self.store.public()['displays'][0]
        self.assertNotIn('web_token', display)
        self.assertEqual(legacy_store(self.temporary.name).public()['displays'], [display])
        path = json.loads(self.request('/api/displays/'+display['id']+'/link', {}, csrf)[0])['path']
        anonymous = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
        self.assertIn(b'wall.js', anonymous.open(self.url+path).read())
        for asset in ('wall.js', 'wall.css'):
            self.assertEqual(anonymous.open(self.url+'/'+asset).status, 200)
        wall = json.loads(anonymous.open(self.url+'/api/wall/'+display['id']+'/state').read())
        self.assertEqual([source['id'] for source in wall['sources']], [source_id])
        self.assertEqual(Image.open(io.BytesIO(anonymous.open(self.url+'/api/wall/'+display['id']+'/artwork?source='+source_id).read())).size, (320,480))
        for endpoint in ('/api/settings', '/api/displays/status', '/api/wall/'+display['id']+'/artwork?source=excluded'):
            with self.assertRaises(HTTPError): anonymous.open(self.url+endpoint)
        self.request('/api/displays/'+display['id']+'/replace-link', {}, csrf)
        with self.assertRaises(HTTPError): anonymous.open(self.url+'/api/wall/'+display['id']+'/state')

    def test_display_status_requires_admin(self):
        display_id = self.store.public()['display']['id']
        self.state.display_status(display_id, 'retrying')
        with self.assertRaises(HTTPError): self.request('/api/displays/status')
        self.setup_admin()
        self.assertEqual(json.loads(self.request('/api/displays/status')[0])[display_id]['state'], 'retrying')

    def test_artwork_navigation_redirects_to_login_but_api_keeps_401(self):
        import requests
        from urllib.parse import parse_qs, urlsplit
        link='/api/artwork/original?source=live-one&kind=live&version=test'
        response=requests.get(self.url+link,headers={'Sec-Fetch-Mode':'navigate'},allow_redirects=False)
        self.assertEqual(response.status_code,303)
        self.assertEqual(parse_qs(urlsplit(response.headers['Location']).query)['next'],[link])
        response=requests.get(self.url+link,headers={'Accept':'application/json'},allow_redirects=False)
        self.assertEqual(response.status_code,401)
        self.assertEqual(response.json(),{'error':'Authentication required'})

    def setup_admin(self):
        body, _ = self.request('/api/auth/setup', {'username':'admin','password':'long secure password'})
        csrf = json.loads(body)['csrf']
        return csrf

    def test_login_csrf_redaction_live_artwork_and_browser_local_selection(self):
        with self.assertRaises(HTTPError) as caught:
            urlopen(self.url+'/api/settings')
        self.assertEqual(caught.exception.code, 401)
        csrf = self.setup_admin()
        settings = json.loads(self.request('/api/settings')[0])
        self.assertNotIn('ha-secret', json.dumps(settings))
        with self.assertRaises(HTTPError) as caught:
            self.request('/api/settings', {'display': {'name':'No CSRF'}})
        self.assertEqual(caught.exception.code, 403)
        live = json.loads(self.request('/api/preview?kind=live&selected=live-one')[0])
        self.assertEqual(live['selected']['title'], 'Current film')
        self.assertEqual(live['selected']['artwork_provider'], 'TMDB')
        self.assertEqual(live['selected']['tmdb_url'], 'https://www.themoviedb.org/movie/7')
        self.assertNotIn('media_player_proxy', json.dumps(live))
        self.assertNotIn('plex.test', json.dumps(live))
        image = Image.open(io.BytesIO(self.request('/api/artwork/original?kind=live&source=live-one')[0]))
        self.assertEqual(image.size, (320, 480))
        logo, response = self.request('/tmdb-logo.svg')
        self.assertEqual(response.headers.get_content_type(), 'image/svg+xml')
        self.assertIn(b'<svg', logo)
        # A second request has no server-side browser selection to inherit.
        self.assertEqual(json.loads(self.request('/api/preview?kind=live')[0])['selected']['id'], 'live-one')
        self.request('/api/settings', {'connections': {'home_assistant': {'token': ''}}}, csrf)
        self.assertEqual(self.store.snapshot()['connections']['home_assistant']['token'], 'ha-secret')

    def test_pair_list_api_requires_csrf_preserves_secrets_and_rejects_empty_pairs(self):
        csrf = self.setup_admin()
        pair = {'id': 'room', 'label': 'Living room',
                'music': {'entity': 'media_player.arc'},
                'video': {'entity': 'media_player.tv', 'artwork_priority': 'plex_first'}}
        with self.assertRaises(HTTPError) as caught:
            self.request('/api/settings', {'sources': [pair]})
        self.assertEqual(caught.exception.code, 403)
        self.request('/api/settings', {'sources': [pair]}, csrf)
        result = json.loads(self.request('/api/settings')[0])
        self.assertEqual(result['sources'][0]['video']['artwork_priority'], 'plex_first')
        self.assertNotIn('ha-secret', json.dumps(result))
        stable = self.store.snapshot()
        with self.assertRaises(HTTPError) as caught:
            self.request('/api/settings', {'sources': [{'id': 'empty'}]}, csrf)
        self.assertEqual(caught.exception.code, 400)
        self.assertEqual(self.store.snapshot(), stable)

    def test_media_players_auth_csrf_filter_order_redaction_and_unsaved_connection(self):
        path = '/api/settings/media-players'
        with self.assertRaises(HTTPError) as caught:
            self.request(path, {})
        self.assertEqual(caught.exception.code, 401)
        csrf = self.setup_admin()
        with self.assertRaises(HTTPError) as caught:
            self.request(path, {})
        self.assertEqual(caught.exception.code, 403)
        before = self.store.snapshot()
        from unittest.mock import Mock
        response = Mock()
        response.json.return_value = [
            {'entity_id': 'media_player.offline', 'state': 'unavailable', 'attributes': {'friendly_name': 'A offline', 'token': 'private'}},
            {'entity_id': 'light.ignore', 'state': 'on'},
            {'entity_id': 'media_player.z', 'state': 'idle', 'attributes': {'friendly_name': 'Z room'}},
            {'entity_id': 'media_player.a', 'state': 'playing', 'attributes': {'friendly_name': 'A room'}}]
        with patch('service.web.requests.get', return_value=response) as get:
            body, _ = self.request(path, {'connection': {'url': 'http://changed.invalid', 'token': 'replacement-secret'}}, csrf)
        players = json.loads(body)['players']
        self.assertEqual([p['entity'] for p in players], ['media_player.a', 'media_player.z', 'media_player.offline'])
        self.assertFalse(players[-1]['available'])
        self.assertNotIn(b'private', body)
        self.assertNotIn(b'replacement-secret', body)
        self.assertEqual(get.call_args.args[0], 'http://changed.invalid/api/states')
        self.assertEqual(get.call_args.kwargs['headers']['Authorization'], 'Bearer replacement-secret')
        self.assertEqual(self.store.snapshot(), before)
        with patch('service.web.requests.get', side_effect=OSError('replacement-secret private URL')):
            with self.assertRaises(HTTPError) as caught:
                self.request(path, {}, csrf)
        self.assertEqual(caught.exception.code, 502)
        self.assertNotIn(b'replacement-secret', caught.exception.read())

    def test_desktop_installer_download_requires_login_and_streams_exact_file(self):
        path = '/downloads/MediaWallDisplay-Setup.exe'
        with self.assertRaises(HTTPError) as caught:
            self.request(path)
        self.assertEqual(caught.exception.code, 401)
        self.setup_admin()
        folder = Path(self.temporary.name) / 'downloads'
        folder.mkdir()
        installer = folder / 'MediaWallDisplay-Setup.exe'
        content = b'MZ-fixture-' * 20000
        installer.write_bytes(content)
        with patch.object(Path, 'with_name', return_value=folder):
            body, response = self.request(path)
            self.assertEqual(body, content)
            self.assertEqual(int(response.headers['Content-Length']), len(content))
            self.assertIn('attachment', response.headers['Content-Disposition'])
            self.assertEqual(response.headers['Cache-Control'], 'no-store')
            installer.unlink()
            with self.assertRaises(HTTPError) as caught:
                self.request(path)
            self.assertEqual(caught.exception.code, 404)

    def test_desktop_handoff_requires_admin_csrf_and_grants_only_display_access(self):
        display = self.store.snapshot()['displays'][0]
        endpoint = '/api/displays/' + display['id'] + '/launch'
        with self.assertRaises(HTTPError) as caught:
            self.request(endpoint, {})
        self.assertEqual(caught.exception.code, 401)
        csrf = self.setup_admin()
        with self.assertRaises(HTTPError) as caught:
            self.request(endpoint, {})
        self.assertEqual(caught.exception.code, 403)
        data = json.loads(self.request(endpoint, {}, csrf)[0])
        self.assertEqual(data['expires_in'], 60)
        self.assertNotIn(display['web_token'], json.dumps(data))
        anonymous = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
        path = '/wall/launch/' + data['code']
        with anonymous.open(self.url + path) as response:
            self.assertEqual(response.status, 200)
            self.assertTrue(response.url.endswith('/wall/' + display['id']))
        with self.assertRaises(HTTPError) as caught:
            anonymous.open(self.url + '/api/settings')
        self.assertEqual(caught.exception.code, 401)
        with self.assertRaises(HTTPError) as caught:
            anonymous.open(self.url + path)
        self.assertEqual(caught.exception.code, 403)
        replaced = json.loads(self.request(endpoint, {}, csrf)[0])
        self.store.rotate_web_token(display['id'])
        with self.assertRaises(HTTPError) as caught:
            anonymous.open(self.url + '/wall/launch/' + replaced['code'])
        self.assertEqual(caught.exception.code, 403)

    def test_persistent_cookie_authenticates_after_server_restart_with_csrf(self):
        csrf = self.setup_admin()
        self.server.shutdown(); self.server.server_close()
        self.server = start_preview(0, '127.0.0.1', settings=self.store, live_state=self.state)
        self.url = 'http://127.0.0.1:' + str(self.server.server_port)
        # Reuse the browser cookie jar without another login.
        status = json.loads(self.request('/api/auth/status')[0])
        self.assertTrue(status['authenticated'])
        self.assertEqual(status['csrf'], csrf)
        self.request('/api/settings')
        with self.assertRaises(HTTPError) as caught:
            self.request('/api/auth/logout', {})
        self.assertEqual(caught.exception.code, 403)
        self.request('/api/auth/logout', {}, csrf)
        self.assertFalse(json.loads(self.request('/api/auth/status')[0])['authenticated'])

    def test_password_change_invalidates_sessions_and_reset_code_survives_reopen(self):
        csrf = self.setup_admin()
        self.request('/api/auth/password', {'current_password':'long secure password','new_password':'another secure password'}, csrf)
        with self.assertRaises(HTTPError) as caught:
            self.request('/api/settings')
        self.assertEqual(caught.exception.code, 401)
        self.store.reset_admin()
        reopened = legacy_store(self.temporary.name)
        reopened.create_admin('newadmin', 'third secure password')
        self.assertTrue(reopened.verify_admin('newadmin', 'third secure password'))

    def test_failed_connection_apply_keeps_last_working_settings(self):
        csrf = self.setup_admin()
        before = self.store.snapshot()
        with patch('service.web.requests.get', side_effect=OSError('private detail')):
            with self.assertRaises(HTTPError) as caught:
                self.request('/api/settings', {'connections': {'home_assistant': {'url':'http://changed.invalid'}}}, csrf)
        self.assertEqual(caught.exception.code, 502)
        self.assertEqual(self.store.snapshot(), before)

    def test_provider_only_apply_preserves_mqtt_and_skips_connection_tests(self):
        csrf = self.setup_admin()
        before = self.store.snapshot()
        self.server.on_apply = Mock()
        with patch('service.web._test_connection') as test, patch('service.web.requests.get') as get:
            self.request('/api/settings', {'connections': {
                'plex': {'server_url': 'http://plex.test:32400'},
                'tmdb': {'token': 'test-only-token'}},
                'source': {'artwork_priority': 'plex_first'}}, csrf)
            test.assert_not_called()
            get.assert_not_called()
        after = self.store.snapshot()
        self.assertEqual(after['connections']['mqtt'], before['connections']['mqtt'])
        self.assertEqual(after['connections']['home_assistant'], before['connections']['home_assistant'])
        self.assertEqual(after['displays'], before['displays'])
        self.assertEqual(after['connections']['tmdb']['token'], 'test-only-token')
        self.server.on_apply.assert_called_once_with()


class ProviderMatchingTests(unittest.TestCase):
    def test_tmdb_match_requires_unique_title_and_year(self):
        results = [{'id':1,'title':'Lucky','release_date':'2026-01-01'},
                   {'id':2,'title':'Lucky','release_date':'2017-01-01'}]
        self.assertEqual(unique_tmdb_match(results, 'Lucky (2026)', '2026', 'movie')['id'], 1)
        self.assertIsNone(unique_tmdb_match(results, 'Lucky', None, 'movie'))

    def test_plex_session_match_rejects_ambiguous_titles(self):
        source = {'title':'Pilot','series_title':'Example'}
        one = [{'title':'Pilot','grandparentTitle':'Example'}]
        self.assertEqual(plex_session_match(one, source), one[0])
        self.assertIsNone(plex_session_match(one+one, source))

    def test_plex_track_exposes_album_and_track_paths_without_tokens(self):
        details = _plex_metadata({'type':'track', 'parentThumb':'/album.jpg', 'thumb':'/track.jpg'})
        self.assertEqual(details['plex_album_image'], '/album.jpg')
        self.assertEqual(details['plex_track_image'], '/track.jpg')
        self.assertNotIn('token', json.dumps(details).lower())

    def test_tmdb_match_adds_original_poster_links_and_versioned_cache(self):
        class Response:
            def __init__(self, value): self.value = value
            def raise_for_status(self): pass
            def json(self): return self.value
        class Session:
            def __init__(self): self.calls = []
            def get(self, url, **kwargs):
                self.calls.append(url)
                if '/search/movie' in url:
                    return Response({'results':[{'id':42,'title':'Example','release_date':'2026-01-01',
                                                 'poster_path':'/search.jpg'}]})
                return Response({'overview':'Verified','poster_path':'/detail.jpg','release_date':'2026-01-01',
                                 'genres':[],'vote_average':7.2,'runtime':101})
        with tempfile.TemporaryDirectory() as temporary:
            session = Session()
            enricher = MetadataEnricher({'tmdb':{'token':'server-only'}}, temporary, session)
            result = enricher.enrich({'media_type':'movie','title':'Example','year':'2026'})
            self.assertEqual(result['tmdb_image'], 'https://image.tmdb.org/t/p/original/detail.jpg')
            self.assertEqual(result['tmdb_url'], 'https://www.themoviedb.org/movie/42')
            self.assertTrue(all(key.startswith('v2|') for key in enricher.cache))


if __name__ == '__main__':
    unittest.main()
