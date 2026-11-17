from tests.fixtures import legacy_store
import copy
import tempfile
import unittest
from unittest.mock import Mock, patch
import queue
import requests
from service.app import DisplayService
from service.settings import SettingsStore
from service.admin_client import AdminClient

class DisplayTests(unittest.TestCase):
    def test_reboot_retries_delivery_then_restores_panel_after_startup_window(self):
        worker=DisplayService.__new__(DisplayService)
        display={'id':'panel','name':'Panel','node':'panel','modules':['media']}
        worker.config={'displays':[display],'media':{'sources':[{'id':'shared'}]}}
        worker.panels=[display];worker.orientation_applied=set()
        worker.mqtt_config={'host':'test'};worker.client=Mock();worker.events=queue.Queue();worker.controls=queue.Queue()
        worker.controls.put('panel');worker.command=Mock(side_effect=[RuntimeError('delivery failed'),None])
        worker.overlay_timer=Mock();worker.panel_retry={};worker.current_profiles={};worker.orientation={'Panel':'portrait'}
        worker.stale=False;worker.shown={'Panel':'old'};worker.shown_artwork={'Panel':'old'};worker.sd_stores={'Panel':Mock()}
        worker.active_profile=Mock(return_value=('portrait',{}));worker.deploy_layout=Mock();worker.show_overlay=Mock();worker.render=Mock()
        worker.fetch_source=Mock(return_value={'id':'shared'});worker.resolve_artwork=lambda s:s
        worker.cache_live_artwork=Mock();worker.live_state=Mock()
        with patch('service.app.time.monotonic',return_value=100):worker.run(once=True)
        self.assertEqual(worker.controls.qsize(),1)
        with patch('service.app.time.monotonic',return_value=101):worker.run(once=True)
        worker.command.assert_called_with(display,'reboot','')
        self.assertEqual(worker.controls.qsize(),0)
        self.assertEqual(worker.panel_retry['Panel'],131)
        for cache in (worker.orientation,worker.shown,worker.shown_artwork,worker.sd_stores):self.assertNotIn('Panel',cache)
        worker.active_profile.reset_mock();worker.render.reset_mock()
        with patch('service.app.time.monotonic',return_value=130):worker.run(once=True)
        worker.active_profile.assert_not_called()
        with patch('service.app.time.monotonic',return_value=131):worker.run(once=True)
        worker.deploy_layout.assert_called_with(display,{})
        worker.render.assert_called_once_with(display,{'id':'shared'},{})
        worker.live_state.display_status.assert_called_with('panel','ready')

    def test_crud_migration_and_assignment_validation(self):
        with tempfile.TemporaryDirectory() as root:
            store=legacy_store(root)
            original=store.public()['display']
            self.assertIsNone(original['source_ids'])
            second={**copy.deepcopy(original), 'id':'bedroom-display', 'name':'Bedroom', 'node':'bedroom', 'url':'http://192.168.1.51', 'source_ids':[store.public()['sources'][0]['id']]}
            store.update_from_public({'displays':[original,second]})
            self.assertEqual(store.public()['display'],original)
            self.assertEqual(legacy_store(root).public()['displays'][1],second)
            stable=store.snapshot()
            for changes in ({'source_ids':[]},{'source_ids':['missing']},{'source_ids':[second['source_ids'][0]]*2}, {'node':original['node']},{'name':original['name']},{'url':original['url']}):
                with self.assertRaises(ValueError):
                    store.update_from_public({'displays':[original,{**second,**changes}]})
                self.assertEqual(store.snapshot(),stable)
            store.update_from_public({'displays':[]})
            self.assertEqual(store.public()['displays'], [])
            store.update_from_public({'displays':[original]})
            self.assertEqual(store.public()['displays'],[original])

    def test_independent_room_filter_rotation_and_reused_data(self):
        worker=DisplayService.__new__(DisplayService)
        worker.config={'source_rotation_seconds':15}
        worker.active_sources=[{'id':'living'},{'id':'htpc'},{'id':'bedroom'}]
        living={'name':'Living','source_ids':['living','htpc']}
        shared={'name':'Mirror','source_ids':['living','htpc']}
        bedroom={'name':'Bedroom','source_ids':['bedroom']}
        with patch('service.app.time.monotonic',return_value=100):
            self.assertEqual(worker.display_source(living)['id'],'living')
            self.assertIs(worker.display_source(shared),worker.active_sources[0])
            self.assertEqual(worker.display_source(bedroom)['id'],'bedroom')
            self.assertEqual(worker.display_source(living,advance=True)['id'],'htpc')
            self.assertEqual(worker.display_source(shared)['id'],'living')
            worker.playback(shared)['auto']=False
        with patch('service.app.time.monotonic',return_value=116):
            self.assertEqual(worker.display_source(living)['id'],'living')
            self.assertEqual(worker.display_source(shared)['id'],'living')
            self.assertEqual(worker.display_source(bedroom)['id'],'bedroom')
        worker.active_sources=[{'id':'bedroom'}]
        self.assertIsNone(worker.display_source(living))

    def test_failed_panel_does_not_prevent_other_render(self):
        worker=DisplayService.__new__(DisplayService)
        displays=[{'name':'Offline','node':'offline','modules':['media']},{'name':'Online','node':'online','modules':['media']}]
        worker.config={'displays':displays,'media':{'sources':[{'id':'shared'}]}}
        worker.mqtt_config={'host':'test'};worker.client=Mock();worker.events=queue.Queue();worker.controls=queue.Queue()
        worker.overlay_timer=Mock();worker.active_profile=Mock(side_effect=[requests.ConnectionError(),('portrait',{})])
        worker.panel_retry={};worker.current_profiles={};worker.orientation={};worker.stale=False;worker.shown={}
        worker.deploy_layout=Mock();worker.show_overlay=Mock();worker.render=Mock()
        worker.fetch_source=Mock(return_value={'id':'shared'});worker.resolve_artwork=lambda s:s
        worker.cache_live_artwork=Mock();worker.live_state=Mock()
        worker.panels=worker.config['displays'];worker.orientation_applied=set();worker.run(once=True)
        worker.render.assert_called_once_with(displays[1],{'id':'shared'},{})
        self.assertIn('Offline',worker.panel_retry)
        worker.fetch_source.assert_called_once()

    def test_panel_http_retries_after_reboot_window(self):
        worker=DisplayService.__new__(DisplayService)
        display={'name':'Panel','node':'panel','modules':['media']}
        worker.config={'displays':[display],'media':{'sources':[{'id':'shared'}]}}
        worker.mqtt_config={'host':'test'};worker.client=Mock();worker.events=queue.Queue();worker.controls=queue.Queue()
        worker.overlay_timer=Mock();worker.panel_retry={};worker.current_profiles={};worker.orientation={};worker.stale=False;worker.shown={}
        worker.active_profile=Mock(side_effect=[requests.ConnectionError(),('portrait',{})])
        worker.deploy_layout=Mock();worker.show_overlay=Mock();worker.render=Mock()
        worker.fetch_source=Mock(return_value={'id':'shared'});worker.resolve_artwork=lambda s:s
        worker.cache_live_artwork=Mock();worker.live_state=Mock()
        with patch('service.app.time.monotonic',return_value=100):
            worker.panels=worker.config['displays'];worker.orientation_applied=set();worker.run(once=True)
        self.assertEqual(worker.panel_retry['Panel'],130)
        with patch('service.app.time.monotonic',return_value=129):
            worker.panels=worker.config['displays'];worker.orientation_applied=set();worker.run(once=True)
        self.assertEqual(worker.active_profile.call_count,1)
        with patch('service.app.time.monotonic',return_value=130):
            worker.panels=worker.config['displays'];worker.orientation_applied=set();worker.run(once=True)
        self.assertEqual(worker.active_profile.call_count,2)
        worker.render.assert_called_once_with(display,{'id':'shared'},{})

    def test_orientation_preference_and_panel_shortcut_persist(self):
        with tempfile.TemporaryDirectory() as root:
            store = legacy_store(root)
            display = store.public()['display']
            self.assertNotIn('preferred_orientation', display)
            store.update_from_public({'displays': [{**display, 'preferred_orientation': 'landscape'}]})
            self.assertEqual(legacy_store(root).public()['display']['preferred_orientation'], 'landscape')
            store.remember_panel_orientation(display['id'], 'portrait')
            self.assertEqual(legacy_store(root).public()['display']['preferred_orientation'], 'portrait')
            with self.assertRaises(ValueError):
                store.update_from_public({'displays': [{**display, 'preferred_orientation': 'sideways'}]})
            with self.assertRaises(ValueError):
                store.update_from_public({'displays': [{**display, 'type': 'web'}]})

    def test_all_four_orientations_persist_and_resolve_panel_readback(self):
        with tempfile.TemporaryDirectory() as root:
            store = legacy_store(root)
            display = store.public()['display']
            worker = DisplayService.__new__(DisplayService)
            worker.session = Mock()
            for name, rotate, size in (
                ('landscape', 0, (800, 480)), ('portrait', 1, (480, 800)),
                ('landscape_inverted', 2, (800, 480)), ('portrait_inverted', 3, (480, 800))):
                with self.subTest(name=name):
                    store.update_from_public({'display': {'preferred_orientation': name}})
                    saved = legacy_store(root).public()['display']
                    self.assertEqual(saved['preferred_orientation'], name)
                    profile = saved['orientations'][name]
                    self.assertEqual((profile['width'], profile['height']), size)
                    self.assertEqual(profile['rotate'], rotate)
                    worker.session.get.return_value.json.return_value = {'rotate': rotate}
                    self.assertEqual(worker.active_profile(saved), (name, profile))
                    store.remember_panel_orientation(display['id'], name)
                    self.assertEqual(legacy_store(root).public()['display']['preferred_orientation'], name)

    def test_orientation_controls_fit_and_do_not_overlap(self):
        from service.app import make_pages
        from service.orientation import PANEL_ORIENTATION_BUTTONS
        for width, height in ((480, 800), (800, 480)):
            controls = [item for item in make_pages(width, height)
                        if item['page'] == 2 and item.get('obj') == 'btn']
            self.assertEqual({item['id'] for item in controls}, {*PANEL_ORIENTATION_BUTTONS, 23})
            for item in controls:
                self.assertGreaterEqual(item['x'], 0)
                self.assertLessEqual(item['x'] + item['w'], width)
                self.assertLessEqual(item['y'] + item['h'], height)
            ordered = sorted(controls, key=lambda item: item['y'])
            for first, second in zip(ordered, ordered[1:]):
                self.assertLessEqual(first['y'] + first['h'], second['y'])

    def test_web_rotation_waits_for_verified_profile_and_retries(self):
        worker = DisplayService.__new__(DisplayService)
        display = {'id': 'panel', 'name': 'Panel', 'node': 'panel', 'modules': ['media'], 'preferred_orientation': 'landscape'}
        worker.config = {'displays': [display], 'media': {'sources': [{'id': 'shared'}]}}
        worker.panels = [display]; worker.orientation_applied = set()
        worker.mqtt_config = {'host': 'test'}; worker.client = Mock(); worker.events = queue.Queue(); worker.controls = queue.Queue()
        worker.overlay_timer = Mock(); worker.panel_retry = {}; worker.current_profiles = {}; worker.orientation = {}; worker.stale = False; worker.shown = {}
        worker.active_profile = Mock(side_effect=[('portrait', {}), requests.ConnectionError(), ('landscape', {})])
        worker.change_orientation = Mock(); worker.deploy_layout = Mock(); worker.show_overlay = Mock(); worker.render = Mock()
        worker.fetch_source = Mock(return_value={'id': 'shared'}); worker.resolve_artwork = lambda s:s
        worker.cache_live_artwork = Mock(); worker.live_state = Mock()
        with patch('service.app.time.monotonic', return_value=100): worker.run(once=True)
        worker.change_orientation.assert_called_once_with(display, 'landscape', from_web=True)
        worker.render.assert_not_called()
        with patch('service.app.time.monotonic', return_value=130): worker.run(once=True)
        worker.live_state.display_status.assert_called_with('panel', 'retrying')
        with patch('service.app.time.monotonic', return_value=160): worker.run(once=True)
        worker.live_state.display_status.assert_called_with('panel', 'ready')
        self.assertIn('panel', worker.orientation_applied)

    def test_cli_upsert_and_removal_preserve_other_display(self):
        client=AdminClient('http://test')
        original={'name':'Living','node':'living','url':'http://first'}
        client.settings=Mock(return_value={'displays':[original]});client.apply=Mock()
        client.upsert_display({'name':'Bedroom','node':'bedroom','url':'http://second','source_ids':['bedroom']})
        self.assertEqual(client.apply.call_args.args[0]['displays'][0],original)
        client.settings=Mock(return_value=client.apply.call_args.args[0])
        client.remove_display('bedroom')
        self.assertEqual(client.apply.call_args.args[0],{'displays':[original]})
        client.session.close()
