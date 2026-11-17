import copy
import tempfile
import unittest
from unittest.mock import Mock, patch

import requests

from service.playback_probe import PlaybackProbe
from service.onboarding import merge_discovery, save_progress
from service.settings import SettingsStore
from tests.test_onboarding import FOUND


class ScreenSetupTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.store = SettingsStore(self.temp.name, environ={})
        self.store.create_admin('testadmin', 'synthetic-password')
        self.store.update_from_public({'connections': {'home_assistant': {'url': 'http://fixture.invalid', 'token': 'synthetic-token'}}})
        self.model = merge_discovery(self.store, copy.deepcopy(FOUND))
        save_progress(self.store, {'action': 'navigate', 'tab': 'displays'}, Mock())

    def draft(self):
        return {'name': 'Screen', 'target': 'browser', 'home_id': 'home', 'room_id': self.model['players'][0]['room_id'],
                'setup_step': 4, 'source_ids': [p['source_id'] for p in self.model['players'][:2]],
                'media_selections': {'music': [self.model['players'][0]['source_id']], 'video': [self.model['players'][1]['source_id']]}}

    def test_scan_all_known_players_is_read_only_and_does_not_leak_artwork_urls(self):
        before = self.store.snapshot()
        states = [{'entity_id': p['entity'], 'state': 'playing' if i < 2 else 'paused', 'attributes': {
            'media_title': 'Film', 'app_name': 'Plex', 'entity_picture': '/api/media_player_proxy/a?token=private',
            'access_token': 'never-output'}} for i, p in enumerate(self.model['players'])]
        probe = PlaybackProbe()
        with patch('service.playback_probe.requests.get', return_value=Mock(json=lambda: states)) as get:
            result = probe.scan(self.store)
        self.assertEqual(len(result['players']), 3)
        self.assertEqual(result['players'][2]['state'], 'paused')
        self.assertNotIn('private', str(result))
        self.assertNotIn('never-output', str(result))
        self.assertEqual(self.store.snapshot(), before)
        get.assert_called_once()
        with patch('service.playback_probe.requests.get', side_effect=requests.ConnectionError):
            with self.assertRaises(requests.ConnectionError):
                probe.scan(self.store)
        self.assertEqual(probe.pictures, {})

    def test_missing_players_and_external_artwork(self):
        probe = PlaybackProbe()
        states = [{'entity_id': self.model['players'][0]['entity'], 'state': 'idle', 'attributes': {'entity_picture': 'http://outside.invalid/image'}}]
        with patch('service.playback_probe.requests.get', return_value=Mock(json=lambda: states)):
            result = probe.scan(self.store)
        self.assertEqual(result['players'][1]['state'], 'unavailable')
        self.assertFalse(result['players'][0]['has_artwork'])
        with patch('service.playback_probe.requests.get') as get:
            self.assertIsNone(probe.artwork(self.store, self.model['players'][0]['entity']))
            get.assert_not_called()

    def test_tv_music_tv_scan_uses_input_not_title_or_content_type(self):
        before = self.store.snapshot()
        self.assertEqual(before['onboarding']['associations'], [])
        states = [{'entity_id': p['entity'], 'state': 'playing', 'attributes': {
            'source': 'TV', 'media_title': 'TV Audio', 'media_content_type': 'music',
            'entity_picture': '/old-music-cover.png'}} for p in self.model['players']]
        probe = PlaybackProbe()
        with patch('service.playback_probe.requests.get', return_value=Mock(json=lambda: states)):
            first = probe.scan(self.store)['players']
            self.assertEqual([p['tv_audio'] for p in first], [True, False, True])
            self.assertEqual([p['has_artwork'] for p in first], [False, True, False])
            for index, source in ((0, 'Spotify'), (2, None)):
                states[index]['attributes'].update(source=source, media_title='TV', media_artist='Fixture artist')
            music = probe.scan(self.store)['players']
            self.assertTrue(all(not p['tv_audio'] and p['has_artwork'] for p in music))
            for index in (0, 2):
                states[index]['attributes']['source'] = ' tV '
            again = probe.scan(self.store)['players']
            self.assertEqual([p['tv_audio'] for p in again], [True, False, True])
            self.assertEqual([p['has_artwork'] for p in again], [False, True, False])
        self.assertEqual(self.store.snapshot(), before, 'Classification must not mutate selections or associations')

    def test_new_screen_validation_persistence_and_cancel(self):
        draft = self.draft()
        for change in ({'room_id': ''}, {'setup_step': 3}, {'media_selections': {'video': ['invalid'], 'music': []}}):
            before = self.store.snapshot()
            with self.assertRaises(ValueError):
                save_progress(self.store, {'action': 'finish', 'display_draft': {**draft, **change}}, Mock())
            self.assertEqual(before, self.store.snapshot())
        save_progress(self.store, {'action': 'save', 'display_draft': draft}, Mock())
        reopened = SettingsStore(self.temp.name, environ={})
        self.assertEqual(reopened.snapshot()['onboarding']['display_draft'], draft)
        result = save_progress(reopened, {'action': 'finish'}, Mock())
        display = reopened.snapshot()['displays'][0]
        self.assertEqual(display['media_selections'], draft['media_selections'])
        save_progress(reopened, {'action': 'edit_display', 'display_id': result['last_display_id']}, Mock())
        edited = reopened.snapshot()['onboarding']['display_draft']
        edited.update(name='Renamed screen', setup_step=4)
        save_progress(reopened, {'action': 'finish', 'display_draft': edited}, Mock())
        self.assertEqual(reopened.snapshot()['displays'][0]['web_token'], display['web_token'])
        save_progress(reopened, {'action': 'add_display'}, Mock())
        save_progress(reopened, {'action': 'cancel_display'}, Mock())
        self.assertEqual(len(reopened.snapshot()['displays']), 1)
        self.assertFalse(reopened.snapshot()['onboarding']['adding_display'])

    def test_single_category_and_both_categories_do_not_duplicate_source(self):
        for slot in ('video', 'music'):
            with self.subTest(slot=slot):
                draft = self.draft()
                draft.update(name='Screen '+slot, source_ids=[self.model['players'][0]['source_id']],
                             media_selections={slot: [self.model['players'][0]['source_id']], 'music' if slot == 'video' else 'video': []})
                save_progress(self.store, {'action': 'finish', 'display_draft': draft}, Mock())
                self.assertEqual(self.store.snapshot()['displays'][-1]['media_selections'], draft['media_selections'])
                save_progress(self.store, {'action': 'add_display'}, Mock())

    def test_editing_legacy_pair_retains_both_players_and_display_extras(self):
        settings = self.store.snapshot()
        settings.pop('onboarding')
        settings['media']['sources'] = [{'id': 'pair', 'label': 'Living room',
            'music': {'entity': 'media_player.arc', 'kind': 'sonos'},
            'video': {'entity': 'media_player.tv', 'kind': 'apple_tv'}}]
        settings['displays'] = [{'id': 'legacy', 'name': 'Legacy screen', 'type': 'web',
            'source_ids': ['pair'], 'modules': ['media', 'watercan'], 'weather_timezone': 'Pacific/Honolulu'}]
        self.store.save(settings)
        original = self.store.snapshot()['displays'][0]
        model = save_progress(self.store, {'action': 'edit_display', 'display_id': 'legacy'}, Mock())
        self.assertEqual(len(model['display_draft']['source_ids']), 2)
        draft = model['display_draft']
        draft.update(setup_step=4, room_id='living', media_selections={
            'music': [model['players'][0]['source_id']], 'video': [model['players'][1]['source_id']]})
        save_progress(self.store, {'action': 'finish', 'display_draft': draft,
            'rooms': [{'id': 'living', 'name': 'Living room', 'home_id': 'home'}]}, Mock())
        after = self.store.snapshot()['displays'][0]
        self.assertEqual(after['web_token'], original['web_token'])
        self.assertEqual(after['modules'], original['modules'])
        self.assertEqual(after['weather_timezone'], original['weather_timezone'])
        self.assertEqual(len(after['source_ids']), 2)
        self.assertEqual(len(self.store.snapshot()['onboarding']['associations']), 1)

    def test_completed_draft_does_not_block_excluding_one_of_multiple_players(self):
        save_progress(self.store, {'action': 'finish', 'display_draft': self.draft()}, Mock())
        save_progress(self.store, {'action': 'navigate', 'tab': 'connections'}, Mock())
        save_progress(self.store, {'action': 'apply', 'players': [
            {'entity': self.model['players'][0]['entity'], 'enabled': False}]}, Mock())
        display = self.store.snapshot()['displays'][0]
        self.assertEqual(display['source_ids'], [self.model['players'][1]['source_id']])
        self.assertEqual(display['media_selections']['music'], [])
        before = self.store.snapshot()
        with self.assertRaisesRegex(ValueError, 'Existing displays'):
            save_progress(self.store, {'action': 'apply', 'players': [
                {'entity': self.model['players'][1]['entity'], 'enabled': False}]}, Mock())
        self.assertEqual(self.store.snapshot(), before)


if __name__ == '__main__':
    unittest.main()
