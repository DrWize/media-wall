import copy
import io
import json
import queue
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import requests
from PIL import Image

from service.admin_client import AdminClient
from service.settings import SettingsStore
from service.state import LiveState
from service.web import start_preview
from service.watercan import PlantNumbers, PlantWorker, WatercanState, normalize, placeholder, status_text, make_pages
from service.watercan_panel import PlantSDStore, WatercanPanel
from test_sd_storage import Card


def plant(i, state='ok', **attrs):
    return {'entity_id': f'plant.plant_{i}', 'state': state,
            'attributes': {'species': 'Pilea peperomioides', 'problems': [], **attrs}}


class Response:
    def __init__(self, data=None, content=b'', status=200, headers=None):
        self.data, self.content, self.status_code, self.headers = data, content, status, headers or {}
    def json(self): return self.data
    def raise_for_status(self):
        if self.status_code >= 400: raise requests.HTTPError('failed')
    def iter_content(self, size): yield self.content
    def __enter__(self): return self
    def __exit__(self, *args): pass


class DiscoveryTests(unittest.TestCase):
    def test_counts_natural_order_identity_restart_and_disappearance(self):
        for count in (0, 1, 10, 11, 25):
            with self.subTest(count=count), tempfile.TemporaryDirectory() as root:
                state = WatercanState(clock=lambda: 100)
                settings = Mock(); settings.snapshot.return_value = {'connections': {'home_assistant': {'url': 'http://ha.test', 'token': 'private'}}}
                session = Mock(); session.get.return_value = Response([plant(i) for i in range(count, 0, -1)])
                worker = PlantWorker(settings, state, root, session, clock=lambda: 100)
                rows = worker.poll()
                self.assertEqual([p['number'] for p in rows], list(range(1, count+1)))
                self.assertEqual(len(state.snapshot()['plants']), count)
                self.assertTrue(all(state.image(p['entity_id']) == placeholder() for p in rows))
                session.get.return_value = Response([]); worker.poll()
                self.assertEqual(state.snapshot()['plants'], [])
                if count:
                    numbers = PlantNumbers(root)
                    self.assertEqual(numbers.assign(['plant.new'])['plant.new'], count+1)
                    self.assertEqual(numbers.assign(['plant.plant_1'])['plant.plant_1'], 1)

    def test_warning_semantics_and_name_fallbacks(self):
        self.assertEqual(normalize(plant(1), 1)['messages'], ['OK'])
        warnings = [{'sensor_type': 'moisture', 'status': 'lOw', 'current': '90'},
                    {'sensor_type': 'temperature', 'status': 'HIGH'}]
        row = normalize(plant(1, 'problem', problems=warnings), 1)
        self.assertEqual(row['messages'], ['Low moisture', 'High temperature'])
        self.assertEqual(row['severity'], 'warning')
        self.assertNotIn('90', json.dumps(row))
        self.assertEqual(normalize(plant(1, 'problem'), 1)['messages'], ['Warning'])
        raw = plant(1, 'problem', moisture_status='High', temperature_status=None)
        del raw['attributes']['problems']
        self.assertEqual(normalize(raw, 1)['messages'], ['High moisture'])
        for state in ('unknown', 'unavailable'):
            self.assertEqual(normalize(plant(1, state, problems=warnings), 1)['severity'], 'unavailable')
        row = normalize(plant(1, species='', friendly_name='Kitchen'), 1)
        self.assertEqual(row['name'], 'Kitchen')
        self.assertEqual(normalize(plant(1, species=''), 1)['name'], 'plant.plant_1')
        self.assertEqual(normalize(plant(1, conductivity_status=None), 1)['messages'], ['OK'])

    def test_all_warnings_cycle_and_short_messages_combine(self):
        row = normalize(plant(1, 'problem', problems=[{'sensor_type': 'moisture', 'status': 'Low'}, {'sensor_type': 'temperature', 'status': 'High'}]), 1)
        self.assertEqual(status_text(row, 0), 'Low moisture')
        self.assertEqual(status_text(row, 5), 'High temperature')
        self.assertEqual(status_text(row, 10), 'Low moisture')
        self.assertEqual(status_text({'messages': ['A', 'B']}, 0), 'A; B')

    def test_failed_or_invalid_polls_retain_snapshot_and_freshness(self):
        with tempfile.TemporaryDirectory() as root:
            now = [100]
            state = WatercanState(clock=lambda: now[0], stale_seconds=30); settings = Mock()
            settings.snapshot.return_value = {'connections': {'home_assistant': {'url': 'http://ha.test', 'token': 'private'}}}
            session = Mock(); session.get.return_value = Response([plant(1)])
            worker = PlantWorker(settings, state, root, session, clock=lambda: now[0])
            self.assertTrue(state.snapshot()['connecting']); worker.poll()
            before = state.snapshot()
            for body in ({}, [None], [{'entity_id': 'plant.bad', 'attributes': None}], [plant(1), plant(1)]):
                session.get.return_value = Response(body)
                with self.assertRaises(ValueError): worker.poll()
                self.assertEqual(state.snapshot(), before)
            session.get.side_effect = requests.ConnectionError('private URL')
            with self.assertRaises(requests.ConnectionError): worker.poll()
            now[0] = 130
            self.assertTrue(state.snapshot()['stale']); self.assertEqual(state.snapshot()['last_success'], 100)
            self.assertEqual(state.snapshot()['plants'], before['plants'])
            session.get.side_effect = None; session.get.return_value = Response([plant(2)])
            worker.poll(); self.assertFalse(state.snapshot()['stale'])

    def test_photo_queue_is_latest_only_and_discovery_does_not_download(self):
        with tempfile.TemporaryDirectory() as root:
            settings = Mock(); settings.snapshot.return_value = {'connections': {'home_assistant': {'url': 'http://ha.test', 'token': ''}}}
            session = Mock(); session.get.return_value = Response([plant(1, entity_picture='http://image.test/photo')])
            worker = PlantWorker(settings, WatercanState(), root, session)
            worker.thumbnail = Mock(side_effect=AssertionError('Photo download must be separate'))
            for _ in range(3): worker.poll(download=False)
            self.assertEqual(worker.image_jobs.qsize(), 1)
            self.assertEqual(session.get.call_count, 3)

    def test_public_snapshot_has_no_image_urls_attributes_or_secrets(self):
        row = normalize(plant(1, entity_picture='https://host/private?token=secret'), 1)
        state = WatercanState(); state.publish([row], {})
        serialized = json.dumps(state.snapshot())
        for text in ('https://', 'token=', 'attributes', 'current', 'min', 'max'): self.assertNotIn(text, serialized)


class ThumbnailTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.now = [100]; self.session = Mock()
        self.worker = PlantWorker(Mock(), WatercanState(), self.temp.name, self.session, clock=lambda: self.now[0])
        self.ha = {'url': 'http://ha.test:8123', 'token': 'secret'}
        out = io.BytesIO(); Image.new('RGB', (20, 80), 'green').save(out, 'PNG'); self.data = out.getvalue()

    def test_cache_dimensions_content_sharing_and_daily_refresh(self):
        self.session.get.return_value = Response(content=self.data)
        first = self.worker.thumbnail('/local/plant.png', self.ha)
        self.assertEqual(Image.open(io.BytesIO(first[1])).size, (48,48))
        self.assertEqual(self.worker.thumbnail('/local/plant.png', self.ha), first)
        self.assertEqual(self.session.get.call_count, 1)
        self.assertEqual(self.worker.thumbnail('https://image.test/other', self.ha), first)
        self.now[0] += 86400; self.worker.thumbnail('/local/plant.png', self.ha)
        self.assertEqual(self.session.get.call_count, 3)

    def test_cross_origin_redirects_never_receive_ha_auth(self):
        self.session.get.side_effect = [Response(status=302, headers={'Location': 'http://external.test/photo'}), Response(content=self.data)]
        self.worker.thumbnail('/image', self.ha)
        calls = self.session.get.call_args_list
        self.assertEqual(calls[0].kwargs['headers'], {'Authorization': 'Bearer secret'})
        self.assertEqual(calls[1].kwargs['headers'], {})
        self.assertFalse(calls[0].kwargs['allow_redirects'])

    def test_broken_photos_retry_and_cache_is_bounded(self):
        self.session.get.return_value = Response(content=b'not an image')
        self.assertEqual(self.worker.thumbnail('http://external.test/image', self.ha)[1], placeholder())
        self.worker.thumbnail('http://external.test/image', self.ha)
        self.assertEqual(self.session.get.call_count,1)
        self.now[0] += 60; self.worker.thumbnail('http://external.test/image', self.ha)
        self.assertEqual(self.session.get.call_count,2)
        for i in range(140): self.worker.thumbnail(f'http://external.test/{i}', self.ha)
        self.assertEqual(len(self.worker.cache),128)
        self.assertEqual(self.worker.thumbnail('file:///secret', self.ha)[1],placeholder())


class PanelTests(unittest.TestCase):
    def test_native_layouts_fit_both_orientations_and_contain_only_ten_photos(self):
        for width,height in ((480,800),(800,480)):
            objects=make_pages(width,height)
            self.assertEqual(sum(p.get('obj')=='img' and p['id'] != 8 for p in objects),10)
            self.assertEqual(len({p['id'] for p in objects}),len(objects))
            for obj in objects[1:]:
                self.assertLessEqual(obj['x']+obj['w'],width)
                self.assertLessEqual(obj['y']+obj['h'],height)
            self.assertNotIn('%',json.dumps(objects))

    def test_sd_namespace_reuse_eviction_and_media_protection(self):
        card=Card(); card.files['/poster/movies/media-0123456789abcdef.png']=b'preserve'
        store=PlantSDStore(card,'http://panel'); photos={'plant.one':placeholder()}
        paths=store.prepare_page(photos);store.mark_visible(paths.values())
        calls=len(card.calls);self.assertEqual(store.prepare_page(photos),paths);self.assertEqual(len(card.calls),calls)
        reopened=PlantSDStore(card,'http://panel');self.assertEqual(reopened.prepare_page(photos),paths)
        self.assertEqual(card.files['/poster/movies/media-0123456789abcdef.png'],b'preserve')
        self.assertTrue(all(PlantSDStore.managed(p) for p in paths.values()))
        with self.assertRaises(Exception): store.remove(next(iter(paths.values())))
        store.MAX_ITEMS=2; store.prepare_page({'plant.two':b'second'})
        store.prepare_page({'plant.three':b'third'})
        self.assertIn(next(iter(paths.values())),card.files)
        self.assertEqual(len(store.index['items']),2)

    def test_independent_paging_clamping_and_changed_properties(self):
        owner=Mock();owner.session=Card();owner.current_profiles={'A':{'width':480,'height':800},'B':{'width':800,'height':480}}
        state=WatercanState();rows=[normalize(plant(i),i) for i in range(1,26)]
        state.publish(rows,{})
        owner.live_state=LiveState();owner.live_state.watercan=state
        panel=WatercanPanel(owner,state)
        a={'name':'A','url':'http://panel','modules':['media','watercan']};b={**a,'name':'B'}
        panel.event(a,'hasp/a/state/p1b18');panel.event(b,'hasp/b/state/p1b18')
        batches = [json.loads(call.args[2]) for call in owner.command.call_args_list if call.args[1] == 'json']
        self.assertTrue(batches)
        self.assertTrue(all(len(batch) <= 4 for batch in batches))
        first_rows = {item['id']: item for batch in batches for item in batch if item.get('page') == 3}
        self.assertEqual(first_rows[11]['text'], '1')
        self.assertEqual(first_rows[48]['text'], 'Pilea peperomioides')
        self.assertEqual(first_rows[49]['text'], 'OK')
        panel.event(a,'hasp/a/state/p3b62');self.assertEqual(panel.view(a)['page'],1);self.assertEqual(panel.view(b)['page'],0)
        owner.command.reset_mock();panel.render(a,owner.current_profiles['A']);owner.command.assert_not_called()
        # The panel can lose its rows without the HA snapshot changing. Opening
        # Plants again must restore all values instead of trusting the cache.
        panel.begin(a);panel.render(a,owner.current_profiles['A'])
        restored = [item for call in owner.command.call_args_list if call.args[1] == 'json'
                    for item in json.loads(call.args[2])]
        self.assertEqual(len(restored), 43)
        self.assertEqual(next(item for item in restored if item['id'] == 12)['text'], 'Pilea peperomioides')
        state.publish(rows[:1],{});panel.render(a,owner.current_profiles['A']);self.assertEqual(panel.view(a)['page'],0)
        panel.event(a,'hasp/a/state/p3b60');self.assertFalse(panel.active(a));self.assertTrue(panel.active(b))
        owner.render.assert_called_once_with(a, owner.display_source.return_value, owner.current_profiles['A'])
        self.assertFalse(panel.event({**a,'modules':['media']},'hasp/a/state/p1b18'))


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.settings=SettingsStore(self.temp.name);self.settings.create_admin(self.settings.setup_code_for_startup(),'admin','long-password-test')
        self.settings.update_from_public({'displays':[{'id':'webtest','type':'web','name':'Web','source_ids':None,'modules':['media','watercan']}]})
        self.live=LiveState();row=normalize(plant(1),1);row['thumbnail_version']='photo'
        self.live.watercan.publish([row],{'photo':placeholder()})
        self.server=start_preview(port=0,host='127.0.0.1',settings=self.settings,live_state=self.live)
        self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
        self.base=f'http://127.0.0.1:{self.server.server_port}'

    def get(self,path,cookie=''):
        return urlopen(Request(self.base+path,headers={'Cookie':cookie}),timeout=4).read()

    def test_admin_and_display_access_and_disabled_modules(self):
        for path in ('/api/watercan','/api/watercan/thumbnail?entity=plant.plant_1'):
            with self.assertRaises(HTTPError) as caught:self.get(path)
            self.assertEqual(caught.exception.code,401)
        admin=AdminClient(self.base);admin.login('admin','long-password-test');self.addCleanup(admin.close)
        self.assertEqual(len(admin.request('GET','/api/watercan')['plants']),1)
        display=self.settings.snapshot()['displays'][0];cookie='wall_webtest='+display['web_token']
        self.assertEqual(len(json.loads(self.get('/api/wall/webtest/watercan',cookie))['plants']),1)
        self.assertEqual(self.get('/api/wall/webtest/plant-thumbnail?entity=plant.plant_1',cookie),placeholder())
        with self.assertRaises(HTTPError) as caught:self.get('/api/watercan',cookie)
        self.assertEqual(caught.exception.code,401)
        with self.assertRaises(HTTPError) as caught:self.get('/api/wall/webtest/plant-thumbnail?entity=plant.missing',cookie)
        self.assertEqual(caught.exception.code,404)
        self.settings.update_from_public({'display':{'modules':['media']}})
        with self.assertRaises(HTTPError) as caught:self.get('/api/wall/webtest/watercan',cookie)
        self.assertEqual(caught.exception.code,403)
        self.settings.rotate_web_token('webtest')
        with self.assertRaises(HTTPError) as caught:self.get('/api/wall/webtest/state',cookie)
        self.assertEqual(caught.exception.code,403)

    def test_modules_crud_and_validation(self):
        admin=AdminClient(self.base);admin.login('admin','long-password-test');self.addCleanup(admin.close)
        for modules in ([],['media','other'],['media','watercan','watercan'],'watercan',['media',{}]):
            with self.assertRaises(ValueError):self.settings.update_from_public({'display':{'modules':modules}})
        result=admin.request('POST','/api/displays/webtest/update',{'modules':['media']})
        self.assertEqual(result['display']['modules'],['media'])
        self.assertEqual(json.loads(self.get('/api/wall/webtest/state','wall_webtest='+self.settings.snapshot()['displays'][0]['web_token']))['modules'],['media'])

    def test_web_only_runner_discovers_without_mqtt_and_closes_workers(self):
        from service.app import ServiceRunner
        with patch('service.app.PlantWorker') as worker, patch('service.app.DisplayService') as media:
            runner=ServiceRunner(self.settings,self.live)
            runner.start()
            runner.stop()
            worker.return_value.start.assert_called_once()
            worker.return_value.close.assert_called_once()
            if media.called:
                self.assertEqual(media.call_args.args[0]['displays'][0]['type'],'web')

    def test_photo_work_does_not_reset_discovery_timestamp(self):
        with tempfile.TemporaryDirectory() as root:
            session=Mock();session.get.return_value=Response([plant(1)])
            worker=PlantWorker(self.settings,self.live.watercan,root,session,clock=lambda:100)
            worker.poll(download=False)
            job=worker.image_jobs.get_nowait()
            worker.download_photos(*job)
            self.assertEqual(self.live.watercan.snapshot()['last_success'],100)
            # A newer list must never be replaced by an old queued photo batch.
            current=normalize(plant(2),2)
            self.live.watercan.publish([current],{},success=101)
            worker.download_photos(*job)
            self.assertEqual(self.live.watercan.snapshot()['plants'],[current])


if __name__ == '__main__': unittest.main()
