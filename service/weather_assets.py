"""Separate weather SD namespace and asynchronous missing-asset uploads."""
import hashlib
import re
import threading
import time
from pathlib import Path
import requests
from service.sd_storage import SDArtworkStore, SDStorageError

ROOT=Path(__file__).with_name('weather_icons')
class WeatherSDStore(SDArtworkStore):
    INDEX='/poster/weather-index.json'
    @staticmethod
    def managed(path):
        return bool(re.fullmatch(r'/poster/weather-[0-9a-f]{16}\.png',path or ''))
    def ensure(self, data):
        if not self.loaded: self.load()
        digest=hashlib.sha256(data).hexdigest(); path='/poster/weather-'+digest[:16]+'.png'
        if path not in self.files:
            status=self.status()
            if int(status['used'])+len(data)+self.RESERVE > int(status['total'])*8//10:
                raise SDStorageError('Weather icon storage limit reached')
            self.write_verified(path,data)
            self.index['items'][path]={'path':path,'size':len(data),'sha256':digest,'last_displayed':self.clock()}
            self.save_index()
        return path

class WeatherAssets:
    def __init__(self, url):
        self.store=WeatherSDStore(requests.Session(),url)
        self.paths={}; self.pending=set(); self.retry={}; self.lock=threading.Lock(); self.running=False
        self.next_verify=time.monotonic()+300; self.verify_pending=False
    def request(self, names):
        with self.lock:
            self.pending.update(name for name in names if name not in self.paths and time.monotonic()>=self.retry.get(name,0))
            if self.paths and time.monotonic()>=self.next_verify:
                self.verify_pending=True; self.next_verify=time.monotonic()+300
            result=dict(self.paths)
            if (self.pending or self.verify_pending) and not self.running:
                self.running=True
                threading.Thread(target=self._run,name='weather-icons',daemon=True).start()
        return result
    def _run(self):
        while True:
            with self.lock:
                verify=self.verify_pending; self.verify_pending=False
            if verify:
                try:
                    self.store.load()
                    with self.lock:
                        missing={name for name,path in self.paths.items() if path not in self.store.files}
                        for name in missing: self.paths.pop(name,None)
                        self.pending.update(missing)
                except (SDStorageError,OSError,ValueError):
                    self.store.loaded=False
            with self.lock:
                if not self.pending: self.running=False; return
                name=self.pending.pop()
            try:
                data=(ROOT/'png'/(name+'.png')).read_bytes()
                path=self.store.ensure(data)
                with self.lock: self.paths[name]=path
            except (SDStorageError,OSError,ValueError):
                self.store.loaded=False
                with self.lock: self.retry[name]=time.monotonic()+300
