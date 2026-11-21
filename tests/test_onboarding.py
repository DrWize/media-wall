import concurrent.futures
import copy
import http.cookiejar
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPCookieProcessor

from service.onboarding import discover, merge_discovery, progress, public_progress, save_progress, preview_media, required
from service.settings import SettingsStore, SessionManager
from service.state import LiveState
from service.web import start_preview


FOUND = {'players': [
    {'entity': 'media_player.sonos_kitchen', 'label': 'Kitchen Sonos', 'kind': 'sonos', 'available': True, 'area_id': 'kitchen', 'area_name': 'Kitchen'},
    {'entity': 'media_player.apple_tv', 'label': 'Living room Apple TV', 'kind': 'apple_tv', 'available': True, 'area_id': 'living', 'area_name': 'Living room'},
    {'entity': 'media_player.sonos_living', 'label': 'Living room Sonos', 'kind': 'sonos', 'available': False, 'area_id': 'living', 'area_name': 'Living room'}],
    'timezone': 'Europe/Stockholm', 'warning': ''}


class OnboardingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = SettingsStore(self.temp.name, environ={})
        self.test_connection = Mock()

    def connect(self):
        self.store.create_admin('testadmin', 'synthetic-password')
        self.store.update_from_public({'connections': {'home_assistant': {'url': 'http://fixture.invalid', 'token': 'synthetic-token'}}})
        return merge_discovery(self.store, copy.deepcopy(FOUND))

    def stage3(self):
        self.connect()
        save_progress(self.store, {'action': 'next', 'stage': 1}, self.test_connection)
        return save_progress(self.store, {'action': 'next', 'stage': 2}, self.test_connection)

    def draft(self, model, name='Kitchen screen', target='browser'):
        kitchen = model['players'][0]
        return {'name': name, 'target': target, 'home_id': kitchen['home_id'], 'room_id': kitchen['room_id'],
                'source_ids': [kitchen['source_id']], 'follow_room': False, 'clock_timezone': 'Europe/Stockholm'}

    def test_fresh_settings_have_no_placeholder_connections_players_or_displays(self):
        self.assertEqual(self.store.public()['sources'], [])
        self.assertEqual(self.store.public()['displays'], [])
        self.assertIsNone(self.store.public()['source'])
        self.assertEqual(self.store.public()['connections']['home_assistant']['url'], '')
        self.assertFalse(progress(self.store.snapshot())['completed'])
        identity = self.store.snapshot()['connections']['mqtt']['client_id']
        self.assertEqual(SettingsStore(self.temp.name).snapshot()['connections']['mqtt']['client_id'], identity)
        with tempfile.TemporaryDirectory() as other:
            self.assertNotEqual(SettingsStore(other).snapshot()['connections']['mqtt']['client_id'], identity)

    def test_account_creation_is_atomic_and_survives_restart(self):
        def create(name):
            try:
                self.store.create_admin(name, 'synthetic-password')
                return name
            except ValueError:
                return None
        with concurrent.futures.ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(create, ['first', 'second']))
        winner = next(name for name in results if name)
        self.assertEqual(sum(bool(name) for name in results), 1)
        reopened = SettingsStore(self.temp.name, environ={})
        self.assertTrue(reopened.verify_admin(winner, 'synthetic-password'))
        self.assertNotIn('synthetic-password', reopened.path.read_text())

    def test_invalid_account_input_does_not_claim_setup(self):
        for username, password in [('ab', 'long-password'), ('admin', 'short'), (None, 'long-password')]:
            with self.assertRaises(ValueError):
                self.store.create_admin(username, password)
            self.assertTrue(self.store.setup_required())

    def test_panel_worker_uses_installation_identity_and_accepts_anonymous_broker(self):
        from service.app import DisplayService
        model = self.stage3()
        draft = self.draft(model, target='esp32')
        draft.update(node='fixture', url='http://panel.invalid')
        save_progress(self.store, {'action': 'finish', 'display_draft': draft, 'connections': {'mqtt': {'host': 'fixture.invalid'}}}, self.test_connection)
        with patch('service.app.mqtt.Client') as factory:
            worker = DisplayService(self.store.effective_config(), self.store.root)
            self.assertEqual(factory.call_args.kwargs['client_id'], self.store.snapshot()['connections']['mqtt']['client_id'])
            factory.return_value.username_pw_set.assert_not_called()
            worker.session.close(); worker.media_session.close()

    def test_reset_invalidates_sessions_and_preserves_configuration(self):
        model = self.stage3()
        save_progress(self.store, {'action': 'finish', 'display_draft': self.draft(model)}, self.test_connection)
        manager = SessionManager(data_root=self.store.root, admin=lambda: self.store.snapshot()['admin'])
        session, _ = manager.create('testadmin')
        before = self.store.snapshot()
        self.store.reset_admin()
        self.assertIsNone(manager.get(session))
        reopened = SettingsStore(self.temp.name)
        self.assertTrue(reopened.setup_required())
        self.assertEqual(reopened.snapshot()['displays'], before['displays'])
        self.assertEqual(reopened.snapshot()['connections'], before['connections'])
        self.assertEqual(json.loads((self.store.root/'sessions.json').read_text())['sessions'], {})

    def test_legacy_configured_install_stays_complete_after_admin_reset(self):
        with tempfile.TemporaryDirectory() as temporary:
            from tests.fixtures import legacy_store
            store = legacy_store(temporary)
            store.create_admin('oldadmin', 'synthetic-password')
            legacy = store.snapshot()
            legacy.pop('onboarding')
            store.save(legacy)
            store.reset_admin()
            store.create_admin('newadmin', 'replacement-password')
            restored = progress(store.snapshot())
            self.assertTrue(restored['completed'])
            self.assertEqual(restored['active_tab'], 'displays')
            self.assertEqual(len(store.snapshot()['displays']), 1)
            self.assertFalse(required(store.snapshot()))

    def test_incomplete_saved_legacy_model_recovers_and_normalizes_player_kind(self):
        with tempfile.TemporaryDirectory() as temporary:
            from tests.fixtures import legacy_store
            store = legacy_store(temporary)
            store.create_admin('testadmin', 'synthetic-password')
            settings = store.snapshot()
            model = progress(settings)
            model.update(completed=False, adding_display=False, stage=3,
                         active_tab='displays', display_draft={})
            model['players'][0]['kind'] = ''
            settings['onboarding'] = model
            store.save(settings)
            recovered = progress(store.snapshot())
            self.assertTrue(recovered['completed'])
            self.assertEqual(recovered['players'][0]['kind'], 'media')
            save_progress(store, {'action': 'save'}, self.test_connection)
            self.assertEqual(progress(store.snapshot())['players'][0]['kind'], 'media')

    def test_discovery_keeps_unavailable_players_room_suggestions_and_manual_names(self):
        model = self.connect()
        self.assertEqual(len(model['rooms']), 2)
        self.assertFalse(model['players'][2]['available'])
        save_progress(self.store, {'players': [{'entity': model['players'][0]['entity'], 'label': 'My kitchen'}]}, self.test_connection)
        found = copy.deepcopy(FOUND)
        found['players'] = found['players'][1:]
        model = merge_discovery(self.store, found)
        self.assertEqual(model['players'][0]['label'], 'My kitchen')
        self.assertFalse(model['players'][0]['available'])

    def test_discovery_reads_ha_areas_and_handles_missing_suggestions(self):
        self.store.update_from_public({'connections': {'home_assistant': {'url': 'http://fixture.invalid'}}})
        states = Mock(); states.json.return_value = [{'entity_id': p['entity'], 'state': 'playing', 'attributes': {'friendly_name': p['label']}} for p in FOUND['players']]
        config = Mock(); config.json.return_value = {'time_zone': 'Pacific/Honolulu'}
        areas = Mock(); areas.json.return_value = [{'entity': p['entity'], 'area_id': p['area_id'], 'area_name': p['area_name'], 'manufacturer': 'Sonos' if p['kind']=='sonos' else 'Apple', 'model': ''} for p in FOUND['players']]
        with patch('service.onboarding.requests.get', side_effect=[states, config]), patch('service.onboarding.requests.post', return_value=areas):
            found = discover(self.store.snapshot())
        self.assertEqual(found['timezone'], 'Pacific/Honolulu')
        self.assertEqual(found['players'][0]['kind'], 'sonos')
        self.assertEqual(found['players'][1]['kind'], 'apple_tv')
        self.assertEqual(found['players'][0]['manufacturer'], 'Sonos')
        self.assertEqual(found['players'][1]['manufacturer'], 'Apple')
        with patch('service.onboarding.requests.get', side_effect=[states, config]), patch('service.onboarding.requests.post', side_effect=ValueError('bad template')):
            self.assertTrue(discover(self.store.snapshot())['warning'])

    def test_connections_and_selections_required_before_next(self):
        self.connect()
        self.test_connection.side_effect = RuntimeError('offline')
        with self.assertRaises(RuntimeError):
            save_progress(self.store, {'action': 'next'}, self.test_connection)
        self.assertEqual(progress(self.store.snapshot())['stage'], 1)
        self.test_connection.side_effect = None
        players = [{'entity': p['entity'], 'enabled': False} for p in FOUND['players']]
        with self.assertRaises(ValueError):
            save_progress(self.store, {'action': 'next', 'players': players}, self.test_connection)

    def test_cast_classification_is_descriptive_and_handles_missing_metadata(self):
        self.store.update_from_public({'connections': {'home_assistant': {'url': 'http://fixture.invalid'}}})
        states = Mock(); states.json.return_value = [
            {'entity_id': 'media_player.remote', 'state': 'unavailable', 'attributes': {'friendly_name': 'Remote TV'}},
            {'entity_id': 'media_player.explicit', 'state': 'idle', 'attributes': {'friendly_name': 'Google Cast office'}},
            {'entity_id': 'media_player.chromecast', 'state': 'playing', 'attributes': {}},
            {'entity_id': 'media_player.unknown', 'state': 'idle', 'attributes': {'friendly_name': 'Generic TV'}}]
        config = Mock(); config.json.return_value = {}
        areas = Mock(); areas.json.return_value = [{'entity': 'media_player.remote', 'manufacturer': 'Google', 'model': 'Chromecast Ultra'}]
        with patch('service.onboarding.requests.get', side_effect=[states, config]), patch('service.onboarding.requests.post', return_value=areas):
            found = discover(self.store.snapshot())
        self.assertEqual([p['device_type'] for p in found['players']], ['chromecast'] * 3 + ['other'])
        self.assertEqual(found['players'][0]['manufacturer'], 'Google')
        self.assertEqual(found['players'][0]['model'], 'Chromecast Ultra')
        self.assertTrue(all(p['kind'] == 'media' for p in found['players']))
        self.assertFalse(found['players'][0]['available'])
        with patch('service.onboarding.requests.get', side_effect=[states, config]), patch('service.onboarding.requests.post', side_effect=ValueError()):
            missing = discover(self.store.snapshot())
        self.assertEqual(missing['players'][0]['device_type'], 'other')
        self.assertEqual(missing['players'][1]['device_type'], 'chromecast')

    def test_many_exclusions_survive_restart_absence_and_rediscovery(self):
        self.connect()
        found = copy.deepcopy(FOUND)
        casts = [{**found['players'][1], 'entity': f'media_player.remote_chromecast_{i}',
                  'label': f'Remote Chromecast {i}', 'kind': 'media', 'device_type': 'chromecast'} for i in range(40)]
        found['players'].extend(casts)
        model = merge_discovery(self.store, found)
        save_progress(self.store, {'players': [{'entity': p['entity'], 'enabled': False} for p in casts[:20]]}, self.test_connection)
        reopened = SettingsStore(self.temp.name, environ={})
        absent = merge_discovery(reopened, copy.deepcopy(FOUND))
        excluded = [p for p in absent['players'] if not p['enabled']]
        self.assertEqual(len(excluded), 20)
        self.assertTrue(all(not p['available'] for p in excluded))
        found['players'].append({**casts[0], 'entity': 'media_player.new_cast', 'label': 'New Chromecast'})
        rediscovered = merge_discovery(reopened, found)
        self.assertEqual(sum(not p['enabled'] for p in rediscovered['players']), 20)
        self.assertTrue(rediscovered['players'][-1]['enabled'])
        restored = save_progress(reopened, {'players': [{'entity': p['entity'], 'enabled': True} for p in casts[:20]]}, self.test_connection)
        self.assertTrue(all(p['enabled'] for p in restored['players']))
        self.assertEqual(restored['players'][3]['source_id'], model['players'][3]['source_id'])

    def test_exclusion_apply_preserves_other_players_and_screen_access(self):
        model = self.stage3()
        draft = self.draft(model); draft['source_ids'] = [p['source_id'] for p in model['players'][:2]]
        save_progress(self.store, {'action': 'finish', 'display_draft': draft}, self.test_connection)
        before = self.store.snapshot()['displays'][0]
        excluded_entity = model['players'][1]['entity']
        result = save_progress(self.store, {'action': 'apply', 'players': [{'entity': excluded_entity, 'enabled': False}]}, self.test_connection)
        after = self.store.snapshot()['displays'][0]
        self.assertEqual(after['source_ids'], [model['players'][0]['source_id']])
        for key in ('id', 'web_token', 'name'):
            self.assertEqual(after[key], before[key])
        self.assertNotIn(model['players'][1]['source_id'], result['active_source_ids'])
        self.assertEqual(len(result['players']), 3)
        self.assertFalse(result['players'][1]['enabled'])
        with self.assertRaisesRegex(ValueError, 'Unsupported field'):
            save_progress(self.store, {'players': [{'entity': excluded_entity, 'device_type': 'sonos'}]}, self.test_connection)
    def test_back_and_save_survive_restart_without_returning_secrets(self):
        self.stage3()
        model = save_progress(self.store, {'action': 'back'}, self.test_connection)
        self.assertEqual(model['stage'], 2)
        reopened = SettingsStore(self.temp.name)
        public = json.dumps(public_progress(reopened))
        self.assertNotIn('synthetic-token', public)
        self.assertNotIn('password_hash', public)
        self.assertEqual(progress(reopened.snapshot())['stage'], 2)
        with self.assertRaises(ValueError):
            save_progress(reopened, {'action': 'next', 'stage': 1}, self.test_connection)

    def test_finish_independent_players_and_confirmed_tv_audio(self):
        model = self.stage3()
        draft = self.draft(model)
        association = {'tv': model['players'][1]['entity'], 'speaker': model['players'][2]['entity']}
        ready = save_progress(self.store, {'action': 'finish', 'display_draft': draft, 'associations': [association]}, self.test_connection)
        sources = self.store.public()['sources']
        self.assertEqual(len(sources), 3)
        self.assertEqual(self.store.public()['display']['source_ids'], [sources[0]['id']])
        self.assertTrue(sources[2]['music']['suppress_tv_audio'])
        self.assertFalse(sources[0]['music']['suppress_tv_audio'])
        self.assertTrue(ready['completed'])
        self.assertTrue(public_progress(SettingsStore(self.temp.name))['completed'])

    def test_multiple_homes_and_displays_preserve_independent_selections(self):
        model = self.stage3()
        homes = model['homes'] + [{'id': 'cabin', 'name': 'Cabin', 'timezone': 'Pacific/Honolulu'}]
        first = save_progress(self.store, {'action': 'finish', 'homes': homes, 'display_draft': self.draft(model)}, self.test_connection)
        first_display = copy.deepcopy(self.store.public()['display'])
        model = save_progress(self.store, {'action': 'add_display'}, self.test_connection)
        self.assertTrue(model['adding_display'])
        self.assertTrue(required(self.store.snapshot()))
        draft = self.draft(model, 'Living screen', 'ha')
        draft['source_ids'] = [model['players'][1]['source_id']]
        save_progress(self.store, {'action': 'finish', 'display_draft': draft}, self.test_connection)
        self.assertEqual(self.store.public()['displays'][0], first_display)
        self.assertEqual(len(self.store.public()['displays']), 2)
        self.assertNotEqual(self.store.public()['displays'][0]['id'], self.store.public()['displays'][1]['id'])
        self.assertFalse(required(self.store.snapshot()))

    def test_legacy_pair_preferences_assignments_and_audio_association_are_preserved(self):
        pair = {'id': 'living', 'label': 'Living room',
                'music': {'entity': 'media_player.sonos', 'kind': 'sonos', 'music_artwork_priority': 'track_first'},
                'video': {'entity': 'media_player.apple', 'artwork_priority': 'plex_first'}}
        self.store.update_from_public({'connections': {'home_assistant': {'url': 'http://fixture.invalid', 'token': 'synthetic-token'}},
                                       'sources': [pair], 'displays': [{'id': 'existing', 'name': 'Existing', 'type': 'web', 'source_ids': ['living']}]})
        self.store.create_admin('testadmin', 'synthetic-password')
        before_token = self.store.snapshot()['displays'][0]['web_token']
        save_progress(self.store, {'action': 'next'}, self.test_connection)
        model = save_progress(self.store, {'action': 'next'}, self.test_connection)
        draft = self.draft(model, 'New screen')
        draft['source_ids'] = [p['source_id'] for p in model['players']]
        save_progress(self.store, {'action': 'finish', 'display_draft': draft}, self.test_connection)
        sources = self.store.public()['sources']
        self.assertEqual(sources[0]['music']['music_artwork_priority'], 'track_first')
        self.assertEqual(sources[1]['video']['artwork_priority'], 'plex_first')
        self.assertTrue(sources[0]['music']['suppress_tv_audio'])
        self.assertEqual(self.store.public()['displays'][0]['source_ids'], [s['id'] for s in sources])
        self.assertEqual(self.store.snapshot()['displays'][0]['web_token'], before_token)

    def test_optional_providers_can_be_missing_or_invalid_without_blocking_media(self):
        model = self.stage3()
        save_progress(self.store, {'action': 'finish', 'connections': {'tmdb': {'token': 'invalid-synthetic-token'}}, 'display_draft': self.draft(model)}, self.test_connection)
        self.assertTrue(self.store.public()['connections']['tmdb']['token_configured'])
        self.assertEqual([call.args[1] for call in self.test_connection.call_args_list], ['home_assistant', 'home_assistant'])

    def test_follow_room_is_opt_in_and_unknown_inputs_do_not_save(self):
        model = self.stage3()
        draft = self.draft(model)
        draft['follow_room'] = True
        save_progress(self.store, {'action': 'finish', 'display_draft': draft}, self.test_connection)
        self.assertEqual(self.store.public()['display']['source_ids'], [model['players'][0]['source_id']])
        before = self.store.snapshot()
        for data in ({'admin': {}}, {'players': [{'entity': 'media_player.unknown'}]}, {'display_draft': {'web_token': 'leak'}}):
            with self.assertRaises(ValueError):
                save_progress(self.store, data, self.test_connection)
            self.assertEqual(self.store.snapshot(), before)

    def test_live_preview_uses_selected_players_without_changing_saved_displays(self):
        model = self.stage3()
        save_progress(self.store, {'display_draft': self.draft(model)}, self.test_connection)
        state = LiveState()
        before = self.store.snapshot()
        playing = {'id': model['players'][0]['source_id'], 'title': 'Fixture music', 'subtitle': 'Fixture artist', 'media_type': 'music'}
        with patch('service.app.DisplayService.fetch_source', return_value=playing) as fetch, patch('service.app.DisplayService.resolve_artwork', side_effect=lambda p:p), patch('service.app.DisplayService.cache_live_artwork'):
            preview = preview_media(self.store, state)
        self.assertEqual(preview['selected']['title'], 'Fixture music')
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(self.store.snapshot(), before)

    def test_native_weather_keeps_forecast_and_clock_timezones_independent(self):
        from datetime import datetime, timezone
        from service.weather_view import present
        model = present({'hourly': [{'datetime': '2026-10-07T13:00:00+00:00', 'condition': 'sunny'}]},
                        {'language': 'en', 'clock_timezone': 'Europe/Stockholm', 'forecast_timezone': 'Pacific/Honolulu'},
                        now=datetime(2026, 10, 7, 12, tzinfo=timezone.utc))
        self.assertEqual(model['clock'], '14:00')
        self.assertEqual(model['hourly'][0]['label'], '03:00')

    def test_four_tabs_start_with_base_and_keep_connection_prerequisites(self):
        self.store.create_admin('testadmin', 'synthetic-password')
        model = public_progress(self.store)
        self.assertEqual(model['active_tab'], 'base')
        self.assertEqual(model['base']['username'], 'testadmin')
        model = save_progress(self.store, {'action': 'next', 'homes': [
            {'id': 'home', 'name': 'Test home', 'timezone': 'Europe/London'}],
            'base': {'clock_format': '12h'}}, self.test_connection)
        self.assertEqual((model['active_tab'], model['stage']), ('connections', 1))
        self.test_connection.assert_not_called()
        before = self.store.snapshot()
        for tab in ('organize', 'displays'):
            with self.assertRaisesRegex(ValueError, 'select at least one'):
                save_progress(self.store, {'action': 'navigate', 'tab': tab}, self.test_connection)
            self.assertEqual(self.store.snapshot(), before)
        model = public_progress(SettingsStore(self.temp.name, environ={}))
        self.assertEqual(model['homes'][0]['name'], 'Test home')
        self.assertEqual(model['base']['clock_format'], '12h')
        model = save_progress(self.store, {'action': 'back'}, self.test_connection)
        self.assertEqual(model['active_tab'], 'base')

    def test_old_progress_resumes_in_corresponding_tab(self):
        self.stage3()
        settings = self.store.snapshot()
        settings['onboarding'].pop('active_tab')
        self.store.save(settings)
        self.assertEqual(public_progress(self.store)['active_tab'], 'displays')
        self.assertTrue(required(self.store.snapshot()))

    def test_completed_tabs_apply_device_changes_without_creating_display(self):
        model = self.stage3()
        save_progress(self.store, {'action': 'finish', 'display_draft': self.draft(model)}, self.test_connection)
        original = self.store.snapshot()['displays'][0]
        for tab in ('base', 'connections', 'organize', 'displays'):
            save_progress(self.store, {'action': 'navigate', 'tab': tab}, self.test_connection)
            self.assertFalse(required(self.store.snapshot()))
        save_progress(self.store, {'action': 'navigate', 'tab': 'organize'}, self.test_connection)
        model = save_progress(self.store, {'action': 'apply', 'players': [
            {'entity': model['players'][0]['entity'], 'label': 'Renamed speaker'}]}, self.test_connection)
        self.assertEqual(len(model['displays']), 1)
        self.assertEqual(self.store.snapshot()['displays'][0], original)
        self.assertEqual(self.store.public()['sources'][0]['label'], 'Renamed speaker')
        self.assertEqual(public_progress(SettingsStore(self.temp.name))['active_tab'], 'organize')

    def test_applying_disabled_assigned_player_is_atomic(self):
        model = self.stage3()
        save_progress(self.store, {'action': 'finish', 'display_draft': self.draft(model)}, self.test_connection)
        before = self.store.snapshot()
        with self.assertRaisesRegex(ValueError, 'Existing displays'):
            save_progress(self.store, {'action': 'apply', 'players': [
                {'entity': model['players'][0]['entity'], 'enabled': False}]}, self.test_connection)
        self.assertEqual(self.store.snapshot(), before)

    def test_edit_display_resumes_and_keeps_identity_token_and_extras(self):
        model = self.stage3()
        model = save_progress(self.store, {'action': 'finish', 'display_draft': self.draft(model)}, self.test_connection)
        first_id = model['last_display_id']
        displays = self.store.public()['displays']
        displays[0].update(idle_weather_entity='weather.fixture', weather_timezone='Pacific/Honolulu', modules=['media', 'watercan'], plants_enabled=False, weather_enabled=False)
        self.store.update_from_public({'displays': displays})
        save_progress(self.store, {'action': 'add_display'}, self.test_connection)
        save_progress(self.store, {'action': 'finish', 'display_draft': self.draft(model, 'Second screen')}, self.test_connection)
        before = self.store.snapshot()['displays']
        model = save_progress(self.store, {'action': 'edit_display', 'display_id': first_id}, self.test_connection)
        self.assertTrue(required(self.store.snapshot()))
        reopened = SettingsStore(self.temp.name)
        self.assertEqual(public_progress(reopened)['editing_display_id'], first_id)
        draft = model['display_draft']; draft['name'] = 'Renamed screen'
        self.assertFalse(draft['plants_enabled'])
        self.assertFalse(draft['weather_enabled'])
        model = save_progress(reopened, {'action': 'finish', 'display_draft': draft}, self.test_connection)
        after = reopened.snapshot()['displays']
        self.assertEqual(len(after), 2)
        self.assertEqual(after[0]['web_token'], before[0]['web_token'])
        self.assertEqual(after[0]['name'], 'Renamed screen')
        self.assertEqual(after[0]['weather_timezone'], 'Pacific/Honolulu')
        self.assertEqual(after[0]['modules'], ['media', 'watercan'])
        self.assertFalse(after[0]['plants_enabled'])
        self.assertFalse(after[0]['weather_enabled'])
        self.assertEqual(after[1], before[1])
        self.assertFalse(required(reopened.snapshot()))

    def test_room_following_applies_only_to_opted_in_displays(self):
        model = self.stage3()
        draft = self.draft(model); draft['follow_room'] = True
        save_progress(self.store, {'action': 'finish', 'display_draft': draft}, self.test_connection)
        save_progress(self.store, {'action': 'add_display'}, self.test_connection)
        save_progress(self.store, {'action': 'finish', 'display_draft': self.draft(model, 'Independent screen')}, self.test_connection)
        found = copy.deepcopy(FOUND)
        found['players'].append({**found['players'][0], 'entity': 'media_player.second_sonos', 'label': 'Second kitchen speaker'})
        model = merge_discovery(self.store, found)
        save_progress(self.store, {'action': 'apply'}, self.test_connection)
        displays = self.store.public()['displays']
        self.assertEqual(len(displays[0]['source_ids']), 2)
        self.assertEqual(displays[1]['source_ids'], [model['players'][0]['source_id']])


class OnboardingAPITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = SettingsStore(self.temp.name, environ={})
        self.server = start_preview(0, '127.0.0.1', settings=self.store)
        self.url = f'http://127.0.0.1:{self.server.server_port}'
        self.client = build_opener(HTTPCookieProcessor(http.cookiejar.CookieJar()))
    def tearDown(self):
        self.server.shutdown(); self.server.server_close(); self.temp.cleanup()
    def request(self, path, data=None, headers=None):
        req = Request(self.url+path, data=json.dumps(data).encode() if data is not None else None,
                      headers={'Content-Type': 'application/json', **(headers or {})})
        with self.client.open(req) as response:
            return response.read(), response
    def setup(self):
        body, _ = self.request('/api/auth/setup', {'username': 'testadmin', 'password': 'synthetic-password'})
        return {'X-CSRF-Token': json.loads(body)['csrf']}
    def test_code_free_setup_login_and_cross_site_rejection(self):
        for headers in ({'Origin': 'http://evil.invalid'}, {'Sec-Fetch-Site': 'cross-site'}):
            with self.assertRaises(HTTPError) as error:
                self.request('/api/auth/setup', {'username': 'intruder', 'password': 'synthetic-password'}, headers)
            self.assertEqual(error.exception.code, 403)
            self.assertTrue(self.store.setup_required())
        csrf = self.setup()
        self.assertIn(b'Connect your', self.request('/setup.js')[0])
        for path in ('/', '/admin', '/setup', '/maintenance'):
            body, response = self.request(path)
            expected = '/maintenance' if path == '/maintenance' else '/setup'
            self.assertEqual(response.geturl(), self.url + expected)
            self.assertIn(b'href="/" data-requires-setup hidden', body)
            submenu = body.split(b'<nav class="site-nav-secondary"', 1)[1].split(b'</nav>', 1)[0]
            self.assertNotIn(b'href="/admin"', submenu)
            current = (b'href="/maintenance" aria-current="page"' if expected == '/maintenance'
                       else b'id="tab-base" aria-current="page"')
            self.assertIn(current, submenu)
        self.assertIn(b'.site-nav', self.request('/site-nav.css')[0])
        with self.assertRaises(HTTPError):
            self.request('/api/auth/setup', {'username': 'other', 'password': 'synthetic-password'})
        self.assertTrue(self.store.verify_admin('testadmin', 'synthetic-password'))
        self.request('/api/auth/logout', {}, csrf)
        login, _ = self.request('/api/auth/login', {'username': 'testadmin', 'password': 'synthetic-password'})
        self.assertTrue(json.loads(login)['onboarding_required'])
    def test_auth_and_csrf_required_for_progress_and_extras_follow_media(self):
        with self.assertRaises(HTTPError) as error:
            self.request('/api/onboarding')
        self.assertEqual(error.exception.code, 401)
        csrf = self.setup()
        with self.assertRaises(HTTPError) as error:
            self.request('/api/onboarding', {'action': 'save'})
        self.assertEqual(error.exception.code, 403)
        self.request('/api/onboarding', {'action': 'save'}, csrf)
        with self.assertRaises(HTTPError) as error:
            self.request('/api/onboarding/extras')
        self.assertEqual(error.exception.code, 400)
    def test_api_complete_flow_and_panel_failure_roll_back(self):
        csrf = self.setup()
        with patch('service.web._test_connection'), patch('service.web.discover', return_value=copy.deepcopy(FOUND)):
            body, _ = self.request('/api/onboarding/discover', {'connections': {'home_assistant': {'url': 'http://fixture.invalid', 'token': 'synthetic-token'}}}, csrf)
            model = json.loads(body)
            self.request('/api/onboarding', {'action': 'next', 'stage': 1}, csrf)
            self.request('/api/onboarding', {'action': 'next', 'stage': 2}, csrf)
            draft = {'name': 'Fixture screen', 'target': 'esp32', 'node': 'fixture', 'url': 'http://panel.invalid', 'home_id': 'home', 'room_id': '', 'source_ids': [model['players'][0]['source_id']]}
            before = self.store.snapshot()
            import requests
            with patch('service.web.requests.get', side_effect=requests.ConnectionError('fixture panel offline')):
                with self.assertRaises(HTTPError) as error:
                    self.request('/api/onboarding', {'action': 'finish', 'display_draft': draft, 'connections': {'mqtt': {'host': 'fixture.invalid'}}}, csrf)
            self.assertEqual(error.exception.code, 502)
            self.assertEqual(self.store.snapshot(), before)
            draft['target'] = 'browser'
            self.request('/api/onboarding', {'action': 'finish', 'display_draft': draft}, csrf)
        status, _ = self.request('/api/auth/status')
        self.assertFalse(json.loads(status)['onboarding_required'])
        self.assertIn(b'Administrator settings', self.request('/admin')[0])
        for path, current in (
            ('/', b'href="/" aria-current="page"'),
            ('/?mode=simulation', b'href="/?mode=simulation" aria-current="page"'),
            ('/setup', b'id="tab-displays" aria-current="page"'),
            ('/admin', b'href="/admin" aria-current="page"'),
            ('/maintenance', b'href="/maintenance" aria-current="page"'),
        ):
            body, _ = self.request(path)
            menu = body.split(b'<nav class="site-nav-primary"', 1)[1].split(b'</nav>', 1)[0]
            for link in ('/', '/setup?tab=base', '/maintenance'):
                self.assertIn(f'href="{link}"'.encode(), menu)
            self.assertEqual(menu.count(b'aria-current="true"'), 1)
            submenu = body.split(b'<nav class="site-nav-secondary"', 1)[1].split(b'</nav>', 1)[0]
            self.assertEqual(submenu.count(b'aria-current="page"'), 1)
            self.assertIn(current, submenu)
            if path == '/?mode=simulation':
                self.assertIn(b'<option value="simulation" selected>', body)

    def test_tab_apply_restarts_worker_and_rolls_back_failure(self):
        csrf = self.setup()
        with patch('service.web._test_connection'), patch('service.web.discover', return_value=copy.deepcopy(FOUND)):
            body, _ = self.request('/api/onboarding/discover', {'connections': {'home_assistant': {'url': 'http://fixture.invalid', 'token': 'synthetic-token'}}}, csrf)
            model = json.loads(body)
            self.request('/api/onboarding', {'action': 'navigate', 'tab': 'displays'}, csrf)
            draft = {'name': 'Fixture screen', 'target': 'browser', 'home_id': 'home', 'room_id': '', 'source_ids': [model['players'][0]['source_id']]}
            self.request('/api/onboarding', {'action': 'finish', 'display_draft': draft}, csrf)
            self.request('/api/onboarding', {'action': 'navigate', 'tab': 'organize'}, csrf)
            before = self.store.snapshot()
            self.server.on_apply = Mock(side_effect=RuntimeError('fixture restart failure'))
            payload = {'action': 'apply', 'players': [{'entity': model['players'][0]['entity'], 'label': 'New label'}]}
            with self.assertRaises(HTTPError) as error:
                self.request('/api/onboarding', payload, csrf)
            self.assertEqual(error.exception.code, 502)
            self.assertEqual(self.store.snapshot(), before)
            self.server.on_apply = Mock()
            self.request('/api/onboarding', payload, csrf)
            self.server.on_apply.assert_called_once()
            self.assertEqual(len(self.store.snapshot()['displays']), 1)

    def test_playback_probe_and_template_require_admin_and_probe_requires_csrf(self):
        for path in ('/api/onboarding/playback/artwork?entity=media_player.apple_tv', '/api/onboarding/viewer-template'):
            with self.assertRaises(HTTPError) as error:
                self.request(path)
            self.assertEqual(error.exception.code, 401)
        csrf = self.setup()
        with self.assertRaises(HTTPError) as error:
            self.request('/api/onboarding/playback', {})
        self.assertEqual(error.exception.code, 403)
        with patch.object(self.server.playback_probe, 'scan', return_value={'players': [], 'checked_at': 'fixture'}) as scan:
            body, _ = self.request('/api/onboarding/playback', {}, csrf)
            self.assertEqual(json.loads(body)['players'], [])
            scan.assert_called_once_with(self.store)
        template, _ = self.request('/api/onboarding/viewer-template')
        self.assertIn(b'id="screen"', template)
        self.assertNotIn(b'<script', template)


if __name__ == '__main__':
    unittest.main()
