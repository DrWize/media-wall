import hashlib
import io
import json
import unittest
from unittest.mock import Mock
import requests
from PIL import Image
from service.sd_storage import SDArtworkStore, SDStorageError, artwork_identity, artwork_path
from service.app import DisplayService

class Response:
    def __init__(self,body=None,status=200):
        self.body=body;self.status_code=status
    def json(self):
        if isinstance(self.body,bytes): return json.loads(self.body)
        return self.body
    def raise_for_status(self):
        if self.status_code>=400: raise requests.HTTPError('failed',response=self)

class Card:
    def __init__(self,total=10_000_000):
        self.files={};self.total=total;self.other_used=0;self.calls=[];self.mounted=True;self.fail_upload=False;self.corrupt=False
    def get(self,url,**kwargs):
        path=url.split('http://panel')[1];self.calls.append(('get',path,kwargs))
        if path=='/sd/status': return Response({'revision':'sd-v1','mounted':self.mounted,'total':self.total,'used':self.other_used+sum(map(len,self.files.values()))})
        if path=='/sd/list': return Response([{'path':p,'size':len(data)} for p,data in self.files.items()])
        return Response(self.files.get(kwargs['params']['path']),200 if kwargs['params']['path'] in self.files else 404)
    def post(self,url,**kwargs):
        path=url.split('http://panel')[1];self.calls.append(('post',path,kwargs))
        if path=='/sd/file':
            if self.fail_upload:return Response(status=507)
            name,data,_=kwargs['files']['file'];self.files[name]=b'bad' if self.corrupt else data
            return Response()
        data=kwargs['data'];content=self.files[data['from']]
        if hashlib.sha256(content).hexdigest()!=data['sha256']: return Response(status=422)
        self.files[data['to']]=self.files.pop(data['from']);return Response()
    def delete(self,url,**kwargs):
        self.calls.append(('delete',url,kwargs));self.files.pop(kwargs['data']['path'],None);return Response()

class SDStorageTests(unittest.TestCase):
    def source(self,title='Example',kind='movie'):
        return {'id':'source','title':title,'media_type':kind,'year':'2026','artwork_provider':'Plex','_artwork_key':('test',title),'_artwork_image':Image.new('RGB',(20,30),'red')}
    def store(self,card=None): return SDArtworkStore(card or Card(),'http://panel',clock=lambda:123)
    def seed(self,store,n,protected=()):
        store.load()
        for i in range(n):
            path=f'/poster/movies/title-{i:016x}.png'; store.session.files[path]=b'x'*100;store.files[path]=100
            store.index['items'][str(i)]={'path':path,'size':100,'last_displayed':i,'sha256':None}
        store.index['screensaver']=list(protected)
    def test_names_identity_and_unknown_year(self):
        s=self.source('Å Movie / : ?');p=artwork_path(s,'a'*64)
        self.assertEqual(p,'/poster/movies/a-movie-2026-plex-aaaaaaaaaaaaaaaa.png')
        s.update(media_type='music',artist='Artist',album='Album',year=None)
        self.assertEqual(artwork_path(s,'b'*64),'/poster/music/artist-album-plex-bbbbbbbbbbbbbbbb.png')
        self.assertNotEqual(artwork_identity(s),artwork_identity({**s,'artist':'Different'}))
    def test_verified_commit_reuse_and_restart(self):
        card=Card();store=self.store(card);s=self.source();path=store.prepare(s,b'image',(480,800));store.displayed(s,path)
        self.assertEqual(json.loads(card.files[store.INDEX])['current'],path)
        before=sum(c[0]=='post' for c in card.calls);self.assertEqual(store.prepare(s,b'image',(480,800)),path)
        self.assertEqual(sum(c[0]=='post' for c in card.calls),before)
        reopened=self.store(card);self.assertEqual(reopened.prepare(s,b'image',(480,800)),path)
        self.assertEqual(sum(c[0]=='post' for c in card.calls),before)
        self.assertTrue(all('/edit' not in c[1] for c in card.calls))
    def test_count_eviction_protects_current_and_screensaver(self):
        store=self.store();self.seed(store,200)
        current=store.index['items']['0']['path']; pinned=store.index['items']['1']['path']
        store.index['current']=current;store.index['screensaver']=[pinned]
        store.prepare(self.source(),b'new',(480,800))
        self.assertIn(current,store.session.files);self.assertIn(pinned,store.session.files)
        self.assertNotIn('2',store.index['items']);self.assertEqual(len(store.index['items']),200)
    def test_byte_limit_counts_unrelated_files_and_reserve(self):
        card=Card(total=1_000_000);store=self.store(card);self.seed(store,3)
        
        for item in store.index['items'].values():
            item['size']=10000;card.files[item['path']]=b'x'*10000;store.files[item['path']]=10000
        card.other_used=800_000-store.RESERVE-15000
        store.prepare(self.source(),b'x'*100,(480,800))
        # Oldest entries are evicted even though item-count limit is not reached.
        self.assertNotIn('0',store.index['items'])
        self.assertLessEqual(card.other_used+sum(map(len,card.files.values())),800_000)
    def test_full_missing_unwritable_and_digest_failure_leave_current(self):
        for fault in ('full','missing','unwritable','digest'):
            with self.subTest(fault=fault):
                card=Card();store=self.store(card);s=self.source();path=store.prepare(s,b'old',(480,800));store.displayed(s,path)
                if fault=='full':card.other_used=card.total
                if fault=='missing':card.mounted=False
                if fault=='unwritable':card.fail_upload=True
                if fault=='digest':card.corrupt=True
                with self.assertRaises(SDStorageError):store.prepare(self.source('Next'),b'new',(480,800))
                self.assertIn(path,card.files);self.assertEqual(store.index['current'],path)
    def test_replacement_deletes_previous_only_after_successful_display(self):
        store=self.store();s=self.source();old=store.prepare(s,b'old',(480,800));store.displayed(s,old)
        new=store.prepare(s,b'new',(480,800));self.assertIn(old,store.session.files)
        store.displayed(s,new);self.assertNotIn(old,store.session.files);self.assertIn(new,store.session.files)
    def test_corrupt_index_does_not_delete_artwork(self):
        card=Card();card.files['/poster/index.json']=b'{invalid';card.files['/poster/movies/test-aaaaaaaaaaaaaaaa.png']=b'x'
        with self.assertRaises(SDStorageError):self.store(card).prepare(self.source(),b'new',(480,800))
        self.assertFalse(any(c[0]=='delete' for c in card.calls))
    def test_worker_failure_preserves_image_and_never_uploads_flash(self):
        obj=DisplayService.__new__(DisplayService);obj.shown={};obj.shown_artwork={};obj.overlay_values={};obj.overlay={};obj.overlay_deadline={};obj.sd_stores={};obj.storage_errors={}
        obj.upload=Mock();obj.transition_to=Mock();obj.prop=Mock();card=Card();card.mounted=False;obj.session=card
        obj.render({'name':'panel','url':'http://panel'},self.source(),{'width':48,'height':80})
        obj.transition_to.assert_not_called();obj.upload.assert_not_called();self.assertIn('panel',obj.storage_errors)
    def test_discovered_external_id_does_not_duplicate_reused_file(self):
        store=self.store();source=self.source();path=store.prepare(source,b'image',(480,800));store.displayed(source,path)
        identified={**source,'plex_item_id':'123'}
        self.assertEqual(store.prepare(identified,b'image',(480,800)),path)
        self.assertEqual(len(store.index['items']),1)

    def test_music_same_album_reuses_download_between_tracks(self):
        obj=DisplayService.__new__(DisplayService);obj.artwork_image_cache={};obj.artwork_failures={}
        obj.fetch_image=Mock(return_value=Image.new('RGB',(20,30),'red'))
        source={**self.source(kind='music'),'artist':'Artist','album':'Album','image_candidates':[{'url':'/cover','transport':'home_assistant','provider':'Home Assistant'}]}
        obj.resolve_artwork(source)
        obj.resolve_artwork({**source,'title':'Another track'})
        obj.fetch_image.assert_called_once()

    def test_flash_upload_rejects_images(self):
        obj=DisplayService.__new__(DisplayService); obj.session=Mock()
        for name in ('poster.png','poster.JPG','idle.png'):
            with self.assertRaises(ValueError): obj.upload({'url':'http://panel'},name,io.BytesIO(b'x'))
        obj.session.post.assert_not_called()

    def test_identity_uses_external_ids_for_same_title_year(self):
        self.assertNotEqual(artwork_identity({**self.source(),'tmdb_id':1}),artwork_identity({**self.source(),'tmdb_id':2}))

    def test_worker_uses_only_sd_image_path(self):
        obj=DisplayService.__new__(DisplayService);obj.shown={};obj.shown_artwork={};obj.overlay_values={};obj.overlay={};obj.overlay_deadline={};obj.sd_stores={};obj.storage_errors={}
        obj.upload=Mock();obj.transition_to=Mock();obj.prop=Mock();obj.session=Card()
        obj.render({'name':'panel','url':'http://panel'},self.source(),{'width':48,'height':80})
        obj.upload.assert_not_called();self.assertTrue(obj.transition_to.call_args.args[1].startswith('S:/poster/movies/'))

    def test_idle_then_same_poster_restores_visible_artwork_and_sd_reference(self):
        obj=DisplayService.__new__(DisplayService);obj.shown={};obj.shown_artwork={};obj.overlay_values={};obj.overlay={};obj.overlay_deadline={};obj.sd_stores={};obj.storage_errors={}
        obj.upload=Mock();obj.transition_to=Mock();obj.prop=Mock();obj.session=Card()
        display={'name':'panel','url':'http://panel'};source=self.source();profile={'width':48,'height':80}
        obj.render(display,source,profile)
        path=obj.sd_stores['panel'].index['current']
        obj.render(display,None,profile)
        self.assertIsNone(obj.sd_stores['panel'].index['current'])
        obj.prop.reset_mock();obj.transition_to.reset_mock();obj.session.calls.clear()
        obj.render(display,source,profile)
        obj.prop.assert_any_call(display,1,'hidden',False)
        obj.transition_to.assert_called_once_with(display,'S:'+path)
        self.assertEqual(obj.sd_stores['panel'].index['current'],path)
        image_uploads=[call for call in obj.session.calls if call[0]=='post' and call[1]=='/sd/file' and call[2]['files']['file'][0].endswith('.png.tmp')]
        self.assertEqual(image_uploads,[])

if __name__=='__main__': unittest.main()
