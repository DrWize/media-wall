import io
import tempfile
import unittest
from unittest.mock import Mock, patch
from PIL import Image
from service.app import DisplayService, make_pages


class DockerPanelRenderingTests(unittest.TestCase):
    def test_pause_status_redraw_fallback_idle_and_resume(self):
        worker = DisplayService.__new__(DisplayService)
        worker.shown = {}; worker.shown_artwork = {}; worker.overlay_values = {}
        worker.overlay = {}; worker.storage_errors = {}
        display = {'name': 'Panel', 'url': 'http://panel.test'}
        profile = {'width': 480, 'height': 800}
        store = Mock(); store.prepare.return_value = '/poster/current.png'
        worker.sd_stores = {'Panel': store}
        worker.session = Mock(); worker.prop = Mock(); worker.transition_to = Mock()
        source = {'id': 'one', 'title': 'Film', 'subtitle': 'Plex', 'source_name': 'Plex',
                  'state': 'playing', '_artwork_key': 'poster',
                  '_artwork_image': Image.new('RGB', (2, 3), 'red')}
        worker.render(display, source, profile)
        worker.prop.reset_mock()
        worker.render(display, {**source, 'state': 'paused'}, profile)
        worker.prop.assert_any_call(display, 16, 'text', 'Plex - Paused')
        worker.prop.reset_mock()
        worker.render(display, source, profile)
        worker.prop.assert_any_call(display, 16, 'text', 'Plex')
        self.assertEqual(worker.transition_to.call_count, 1)
        # Expiry selects another eligible source, or clears artwork/status if
        # none remain. Resuming restores even the same cached poster.
        worker.render(display, {**source, 'id': 'two', 'title': 'Other'}, profile)
        worker.prop.assert_any_call(display, 10, 'text', 'Other')
        worker.render(display, None, profile)
        worker.prop.assert_any_call(display, 1, 'hidden', True)
        worker.prop.assert_any_call(display, 10, 'hidden', False)
        worker.prop.assert_any_call(display, 11, 'hidden', False)
        worker.prop.assert_any_call(display, 16, 'text', '')
        worker.prop.reset_mock()
        worker.render(display, source, profile)
        worker.prop.assert_any_call(display, 1, 'hidden', False)
        worker.prop.assert_any_call(display, 10, 'hidden', True)
        worker.prop.assert_any_call(display, 11, 'hidden', True)
        worker.prop.assert_any_call(display, 16, 'text', 'Plex')

    def test_shared_artwork_is_rendered_per_panel_without_duplicate_fetches(self):
        profiles = [{'rotate': 1, 'width': 480, 'height': 800},
                    {'rotate': 0, 'width': 800, 'height': 480}]
        panels = [{'id': str(i), 'name': f'Panel {i}', 'node': f'panel_{i}',
                   'url': f'http://panel-{i}.test', 'modules': ['media'],
                   'transition': {'mode': 'black_swap', 'cover_ms': 0, 'settle_ms': 0},
                   'orientations': {'portrait': p, 'landscape': p}}
                  for i, p in enumerate(profiles)]
        config = {'home_assistant': {'url': 'http://ha.test', 'token': 'test'},
                  'mqtt': {'host': 'mqtt.test', 'username': 'test', 'password': 'test'},
                  'media': {'sources': [{'id': 'shared', 'entity': 'media_player.test'}]},
                  'displays': panels}
        with tempfile.TemporaryDirectory() as root:
            worker = DisplayService(config, root)
            source = {'id': 'shared', 'title': 'Film', 'media_type': 'movie',
                      '_artwork_key': 'poster', '_artwork_image': Image.new('RGB', (200, 300), 'red')}
            worker.fetch_source = Mock(return_value=source)
            worker.resolve_artwork = lambda s: s
            worker.client = Mock(); worker.command = Mock()
            worker.active_profile = lambda panel: ('portrait', profiles[int(panel['id'])])
            worker.deploy_layout = Mock(); worker.show_overlay = Mock()
            stores = [Mock(), Mock()]
            for i, store in enumerate(stores): store.prepare.return_value = f'/poster/panel-{i}.png'
            with patch('service.app.SDArtworkStore', side_effect=stores):
                worker.run(once=True)
            worker.fetch_source.assert_called_once()
            for i, store in enumerate(stores):
                args = store.prepare.call_args.args
                self.assertEqual(Image.open(io.BytesIO(args[1])).size,
                                 (profiles[i]['width'], profiles[i]['height']))
                store.displayed.assert_called_once_with(source, f'/poster/panel-{i}.png')
                layout = make_pages(profiles[i]['width'], profiles[i]['height'])
                artwork = next(obj for obj in layout if obj.get('page') == 1 and obj.get('id') == 1)
                self.assertEqual((artwork['w'], artwork['h']), Image.open(io.BytesIO(args[1])).size)
            paths = [(call.args[0]['node'], call.args[2]) for call in worker.command.call_args_list
                     if call.args[1] == 'jsonl' and 'S:/poster/' in call.args[2]]
            self.assertEqual(len(paths), 2)
            self.assertEqual({node for node, path in paths}, {'panel_0', 'panel_1'})
            self.assertNotEqual(worker.shown_artwork['Panel 0'], worker.shown_artwork['Panel 1'])
            worker.session.close(); worker.media_session.close()


if __name__ == '__main__': unittest.main()
