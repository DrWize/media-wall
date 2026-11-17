import importlib.util
import json
import os
from pathlib import Path
import subprocess
import unittest
from PIL import Image

ROOT=Path(__file__).resolve().parents[1]
HA_ROOT=Path(os.environ.get('MEDIA_WALL_TEST_HA_ROOT') or ROOT/'.local/ha-reference-not-configured')
HAS_HA_REFERENCE=all((HA_ROOT/name).is_file() for name in ('www/media-wall-card.js', '.storage/lovelace.media_wall'))
spec=importlib.util.spec_from_file_location('bridge',ROOT/'scripts/bridge.py')
bridge=importlib.util.module_from_spec(spec); spec.loader.exec_module(bridge)

class PortraitTests(unittest.TestCase):
    def test_square_art_is_contained(self):
        result=bridge.fit_artwork(Image.new('RGB',(100,100),'red'),(480,800))
        self.assertEqual(result.size,(480,800))
        self.assertEqual(result.getpixel((240,159)),(8,9,11))
        self.assertEqual(result.getpixel((240,160)),(255,0,0))
        self.assertEqual(result.getpixel((240,639)),(255,0,0))
        self.assertEqual(result.getpixel((240,640)),(8,9,11))

    def test_poster_is_not_cropped(self):
        result=bridge.fit_artwork(Image.new('RGB',(200,300),'red'),(480,800))
        self.assertEqual(result.getpixel((0,40)),(255,0,0))
        self.assertEqual(result.getpixel((479,759)),(255,0,0))
        self.assertEqual(result.getpixel((240,760)),(8,9,11))

    def test_esp_scale_layout_contains_and_centres(self):
        layout=bridge.esp_scale_layout((1000,1500),(480,800))
        self.assertEqual(layout['zoom'],123)
        self.assertEqual((layout['x'],layout['y'],layout['w'],layout['h']),(-260,-350,1000,1500))

    def test_black_swap_hides_draw_then_reveals_once(self):
        obj=bridge.Bridge.__new__(bridge.Bridge)
        obj.cfg={'transition':{'mode':'black_swap','cover_ms':100,'settle_ms':850}}
        calls=[]; obj.prop=lambda *args: calls.append(args)
        original=bridge.time.sleep; bridge.time.sleep=lambda seconds: calls.append(('sleep',seconds))
        try:
            obj.transition_to('L:/poster.png')
        finally:
            bridge.time.sleep=original
        self.assertEqual(calls, [(2,'bg_opa',255),('sleep',.1),(1,'src','L:/poster.png'),('sleep',.85),(2,'bg_opa',0)])

    def test_panel_text_uses_font_safe_separators(self):
        self.assertEqual(bridge.panel_text('HTPC · playing • S2'), 'HTPC - playing - S2')

    def test_progress_text(self):
        self.assertEqual(bridge.progress_text({'position':65,'duration':3600}), '1:05 / 60:00')
        self.assertEqual(bridge.progress_text({}), '')

    def test_layout_objects_fit_portrait(self):
        pages=bridge.make_pages({'width':480,'height':800})
        self.assertEqual(len({(o['page'],o['id']) for o in pages}),len(pages))
        for obj in pages:
            if 'x' in obj:
                self.assertLessEqual(obj['x']+obj['w'],480)
                self.assertLessEqual(obj['y']+obj['h'],800)
        self.assertIn((3,31), {(obj['page'],obj['id']) for obj in pages})

    def test_fade_cover_does_not_intercept_touch(self):
        cover=next(obj for obj in bridge.make_pages({'width':480,'height':800}) if obj['page']==1 and obj['id']==2)
        self.assertEqual(cover['click'],0)
        artwork=next(obj for obj in bridge.make_pages({'width':480,'height':800}) if obj['page']==1 and obj['id']==1)
        self.assertEqual(artwork['click'],1)

    def test_bridge_subscribes_to_panel_button_events(self):
        class Client:
            def subscribe(self, topic): self.topic=topic
        obj=bridge.Bridge.__new__(bridge.Bridge)
        obj.base='hasp/nowplaying_test'; obj.connected=__import__('threading').Event()
        obj.events=__import__('queue').Queue()
        obj.on_connect(Client(),None,None,0,None)
        self.assertEqual(obj.events.get_nowait(),('refresh',''))
        self.assertTrue(obj.connected.is_set())

    def test_orientation_profiles_have_expected_dimensions(self):
        obj=bridge.Bridge.__new__(bridge.Bridge)
        obj.cfg={'orientations':{'portrait':{'rotate':1,'width':480,'height':800},
                                 'landscape':{'rotate':0,'width':800,'height':480}}}
        obj.apply_orientation_profile('landscape')
        self.assertEqual((obj.cfg['width'],obj.cfg['height']), (800,480))
        self.assertEqual(obj.orientation_profiles()['portrait']['rotate'],1)

    def test_mqtt_commands_are_local_and_not_retained(self):
        class Client:
            def publish(self,*args,**kwargs): self.sent=(args,kwargs)
        obj=bridge.Bridge.__new__(bridge.Bridge)
        obj.base='hasp/nowplaying_pc'; obj.client=Client()
        obj.prop(10,'text','Åäö')
        args,kw=obj.client.sent
        self.assertEqual(args[0],'hasp/nowplaying_pc/command/jsonl')
        self.assertFalse(kw['retain'])
        self.assertEqual(json.loads(args[1])['text'],'Åäö')

    @unittest.skipUnless(HAS_HA_REFERENCE, 'Optional HA card reference; set MEDIA_WALL_TEST_HA_ROOT')
    def test_empty_live_model(self):
        result=subprocess.run(['node',str(ROOT/'scripts/media-model.mjs'),str(HA_ROOT)],input='[]\n',capture_output=True,text=True,encoding='utf-8',timeout=10)
        self.assertEqual(result.returncode,0,'Model failed to load')
        self.assertEqual(json.loads(result.stdout),[])

    def test_source_rotation_and_removal(self):
        obj=bridge.Bridge.__new__(bridge.Bridge)
        obj.cfg={'source_rotation_seconds':15}
        obj.streams=[{'id':'a'},{'id':'b'}]; obj.selected='a'
        obj.render=lambda: None
        obj.next_source(); self.assertEqual(obj.selected,'b')
        obj.next_source(); self.assertEqual(obj.selected,'a')
        obj.streams=[{'id':'b'}]
        obj.next_source(); self.assertEqual(obj.selected,'b')

    @unittest.skipUnless(HAS_HA_REFERENCE, 'Optional HA card reference; set MEDIA_WALL_TEST_HA_ROOT')
    def test_model_active_idle_and_paused(self):
        dashboard=json.loads((HA_ROOT/'.storage/lovelace.media_wall').read_text(encoding='utf-8'))
        def find(value):
            if isinstance(value,dict):
                if value.get('type')=='custom:media-wall-card': return value
                for v in value.values():
                    result=find(v)
                    if result: return result
            if isinstance(value,list):
                for v in value:
                    result=find(v)
                    if result: return result
        sources=find(dashboard)['sources']
        states=[{'entity_id':s['entity'],'state':'playing','attributes':{'media_title':'Sample','media_content_type':'music'}} for s in sources]
        idle=[{**s,'state':'idle'} for s in states]
        paused=[{**s,'state':'paused','last_changed':'2000-01-01T00:00:00Z'} for s in states]
        result=subprocess.run(['node',str(ROOT/'scripts/media-model.mjs'),str(HA_ROOT)],input='\n'.join(json.dumps(x) for x in [states,idle,paused])+'\n',capture_output=True,text=True,encoding='utf-8',timeout=10)
        self.assertEqual(result.returncode,0,'Model failed')
        active,empty,expired=map(json.loads,result.stdout.splitlines())
        self.assertEqual(len(active),len(sources))
        self.assertEqual(empty,[])
        self.assertEqual(expired,[])

if __name__=='__main__': unittest.main()
