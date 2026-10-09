"""SD-only artwork retention. Internal flash is never an artwork destination."""
from __future__ import annotations
import hashlib
import json
import re
import time
import unicodedata

class SDStorageError(RuntimeError):
    pass

def slug(value, limit=48):
    text=unicodedata.normalize('NFKD',str(value or '')).encode('ascii','ignore').decode().lower()
    return re.sub('[^a-z0-9]+','-',text).strip('-')[:limit].strip('-') or 'unknown'

def artwork_identity(source):
    kind=source.get('media_type')
    title=source.get('series_title') if kind=='tv' else source.get('album') if kind=='music' else source.get('title')
    # Missing albums use the track title so unrelated tracks never share a slot.
    title=title or source.get('title') or 'unknown'
    stable_id=('tmdb',source['tmdb_id']) if source.get('tmdb_id') else ('plex',source['plex_item_id']) if source.get('plex_item_id') else None
    identity=json.dumps([kind,stable_id] if stable_id else [kind,title,source.get('artist') if kind=='music' else None,source.get('year')],ensure_ascii=False)
    return hashlib.sha256(identity.encode()).hexdigest()[:16]

def artwork_path(source,digest):
    kind=source.get('media_type'); folder={'movie':'movies','tv':'tv','music':'music'}.get(kind,'movies')
    title=(source.get('series_title') if kind=='tv' else source.get('album') if kind=='music' else source.get('title')) or source.get('title')
    readable=slug((str(source.get('artist') or '')+' '+str(title or '')) if kind=='music' else title)
    year=str(source.get('year') or '')
    year='-'+year if re.fullmatch(r'(19|20)\d{2}',year) else ''
    provider=slug(source.get('artwork_provider'),16)
    provider_id=str(source.get('tmdb_id') or '') if provider=='tmdb' else ''
    suffix=f'-{provider_id}' if provider_id.isdigit() else ''
    return f'/poster/{folder}/{readable}{year}-{provider}{suffix}-{digest[:16]}.png'

class SDArtworkStore:
    INDEX='/poster/index.json'
    MAX_ITEMS=200
    RESERVE=256*1024  # index rewrite and filesystem allocation headroom
    def __init__(self,session,base,clock=time.time):
        self.session=session; self.base=base.rstrip('/'); self.clock=clock
        self.index=None; self.files={}; self.loaded=False

    def request(self,method,path,**kwargs):
        try:
            response=getattr(self.session,method)(self.base+path,timeout=30,**kwargs)
            response.raise_for_status()
            return response
        except Exception as error:
            # Do not propagate URL/body content from panel responses.
            import requests
            if isinstance(error,(requests.RequestException,OSError)):
                raise SDStorageError('SD unavailable or unwritable') from error
            raise

    def status(self):
        value=self.request('get','/sd/status').json()
        if value.get('revision')!='sd-v1' or not value.get('mounted') or int(value.get('total',0))<=0:
            raise SDStorageError('SD missing or unmountable')
        return value

    @staticmethod
    def managed(path):
        return bool(re.fullmatch(r'/poster/(movies|tv|music)/[a-z0-9-]+-[0-9a-f]{16}\.png',path or ''))

    def load(self):
        self.status()
        listing=self.request('get','/sd/list').json()
        self.files={item['path']:int(item['size']) for item in listing}
        self.index={'schema':1,'items':{},'screensaver':[],'current':None}
        if self.INDEX in self.files:
            try:
                value=self.request('get','/sd/file',params={'path':self.INDEX}).json()
                if value.get('schema')!=1 or not isinstance(value.get('items'),dict) or not isinstance(value.get('screensaver'),list):
                    raise ValueError('Invalid index')
                for item in value['items'].values():
                    if not self.managed(item.get('path')): raise ValueError('Invalid artwork path')
                if value.get('current') and not self.managed(value['current']): raise ValueError('Invalid current path')
                if any(not self.managed(path) for path in value['screensaver']): raise ValueError('Invalid reference')
                self.index=value
            except (ValueError,TypeError,KeyError) as error:
                # Preserve existing files instead of assuming corrupt metadata grants deletion rights.
                raise SDStorageError('SD artwork index needs recovery') from error
        self.loaded=True
        # Only known managed PNGs are adopted; user files outside these names are untouched.
        known={i['path'] for i in self.index['items'].values()}
        for path,size in self.files.items():
            if self.managed(path) and path not in known:
                self.index['items']['orphan:'+path]={'path':path,'size':size,'last_displayed':0,'sha256':None}
        self.index['items']={key:item for key,item in self.index['items'].items() if item['path'] in self.files}

    def write_verified(self,path,data):
        temporary=path+'.tmp'
        digest=hashlib.sha256(data).hexdigest()
        self.request('post','/sd/file',files={'file':(temporary,data,'application/octet-stream')})
        # The firmware checks the digest of the stored temporary file before rename.
        self.request('post','/sd/commit',data={'from':temporary,'to':path,'sha256':digest})
        self.files[path]=len(data)

    def save_index(self):
        self.write_verified(self.INDEX,json.dumps(self.index,ensure_ascii=False,separators=(',',':')).encode())

    def protected(self):
        return set(self.index['screensaver']) | {self.index.get('current')}

    def remove(self,path):
        if not self.managed(path) or path in self.protected(): raise SDStorageError('Cannot evict referenced artwork')
        self.request('delete','/sd/file',data={'path':path}); self.files.pop(path,None)
        self.index['items']={key:item for key,item in self.index['items'].items() if item['path']!=path}

    def prepare(self,source,data,dimensions):
        if not self.loaded: self.load()
        status=self.status(); digest=hashlib.sha256(data).hexdigest(); key=artwork_identity(source)
        existing=self.index['items'].get(key)
        self.last_cache_hit = bool(existing and existing.get('sha256') == digest and existing['path'] in self.files)
        # Enforce the limits even when reopening an already cached image.
        while len(self.index['items']) > self.MAX_ITEMS or int(status['used']) + self.RESERVE > int(status['total'])*8//10:
            eligible=[i for k,i in self.index['items'].items() if i['path'] not in self.protected() and k!=key]
            if not eligible: raise SDStorageError('SD storage limit reached; referenced artwork is protected')
            victim=min(eligible,key=lambda i:i.get('last_displayed',0)); self.remove(victim['path']); self.save_index(); status=self.status()
        if existing and existing.get('sha256')==digest and existing['path'] in self.files:
            return existing['path']
        path=artwork_path(source,digest)
        if path not in self.files:
            limit=int(status['total'])*8//10
            used=int(status['used']); new_slot=not existing
            while len(self.index['items'])+int(new_slot)>self.MAX_ITEMS or used+len(data)+self.RESERVE>limit:
                eligible=[i for k,i in self.index['items'].items() if i['path'] not in self.protected() and k!=key]
                if not eligible: raise SDStorageError('SD storage limit reached; referenced artwork is protected')
                victim=min(eligible,key=lambda i:i.get('last_displayed',0)); old_size=victim['size']
                self.remove(victim['path']); used-=old_size
                self.save_index()
            self.write_verified(path,data)
        # An adopted file or newly discovered external ID can change the item key.
        # Keep a single metadata record for a reused physical image.
        self.index['items']={k:i for k,i in self.index['items'].items() if i['path']!=path or k==key}
        self.index['items'][key]={'path':path,'sha256':digest,'size':len(data),'title':source.get('title'),
            'series_title':source.get('series_title'),'artist':source.get('artist'),'album':source.get('album'),
            'year':source.get('year'),'provider':source.get('artwork_provider'),'dimensions':list(dimensions),
            'original_dimensions':list(source['_artwork_image'].size) if source.get('_artwork_image') is not None else list(dimensions),
            'last_displayed':existing.get('last_displayed',0) if existing else 0}
        # Old versions remain protected until display succeeds. Reconcile after switching.
        self.save_index()
        return path

    def displayed(self,source,path):
        self.index['current']=path
        self.index['items'][artwork_identity(source)]['last_displayed']=self.clock()
        self.save_index()
        retained={i['path'] for i in self.index['items'].values()} | self.protected()
        for obsolete in list(self.files):
            if self.managed(obsolete) and obsolete not in retained: self.remove(obsolete)

    def clear_current(self):
        if self.loaded and self.index.get('current'):
            self.index['current']=None; self.save_index()
