"""Verify dedicated SD storage APIs. Reboot exercises require an explicit flag.

Stop the display worker before --exercise-reboot so its index cannot race the test.
No files outside /poster are touched. Card formatting is never performed.
"""
import argparse
import hashlib
import json
import time
from pathlib import Path
import requests

parser=argparse.ArgumentParser();parser.add_argument('--panel',default='http://nowplaying_7.local');parser.add_argument('--exercise-reboot',action='store_true');parser.add_argument('--output');args=parser.parse_args()
args.output=args.output or ('.local/runtime/sd-verification.json' if args.exercise_reboot else '.local/runtime/sd-readback-final.json')
base=args.panel.rstrip('/');session=requests.Session()
def req(method,path,**kwargs):
    response=getattr(session,method)(base+path,timeout=20,**kwargs);response.raise_for_status();return response
def read(path):return req('get','/sd/file',params={'path':path}).content
def put(path,data):req('post','/sd/file',files={'file':(path,data,'application/octet-stream')})
def commit(source,target,data):return req('post','/sd/commit',data={'from':source,'to':target,'sha256':hashlib.sha256(data).hexdigest()})
status=req('get','/sd/status').json();assert status['mounted'] and status['revision']=='sd-v1'
index_path='/poster/index.json';data=read(index_path);index=json.loads(data)
verified=0
for item in index['items'].values():
    image=read(item['path']);assert hashlib.sha256(image).hexdigest()==item['sha256'];verified+=1
result={'mounted':True,'capacity':status['total'],'used':status['used'],'verified_artwork_files':verified,'tests':['SD readback SHA256']}
if args.exercise_reboot:
    # Digest rejection must leave no final file and remove its rejected temporary.
    temporary='/poster/screensaver/storage-digest-test.json.tmp';final='/poster/screensaver/storage-digest-test.json'
    assert final not in {i['path'] for i in req('get','/sd/list').json()}
    put(temporary,b'{"verification":true}')
    rejected=session.post(base+'/sd/commit',data={'from':temporary,'to':final,'sha256':'0'*64},timeout=10)
    assert rejected.status_code==422
    assert temporary not in {i['path'] for i in req('get','/sd/list').json()}
    invalid=session.get(base+'/sd/file',params={'path':'/poster/../config.json'},timeout=10);assert invalid.status_code==400
    invalid=session.post(base+'/sd/file',files={'file':(final,b'{}','application/json')},timeout=10);assert invalid.status_code==400
    # Make both index generations identical; simulate a reset between their renames.
    for _ in range(2):put(index_path+'.tmp',data);commit(index_path+'.tmp',index_path,data)
    assert read(index_path+'.previous.json')==data
    req('delete','/sd/file',data={'path':index_path})
    leftover='/poster/screensaver/storage-interrupted-test.json.tmp';put(leftover,b'{"partial":true}')
    before=req('get','/list?dir=/').json()
    req('get','/reboot')
    deadline=time.monotonic()+60; recovered=False
    while time.monotonic()<deadline:
        time.sleep(2)
        try:
            info=req('get','/api/info/').json();health=req('get','/sd/status').json()
            listing={i['path'] for i in req('get','/sd/list').json()}
            if health['mounted'] and leftover not in listing and index_path in listing:
                assert read(index_path)==data
                assert before==req('get','/list?dir=/').json()
                recovered=True;break
        except requests.RequestException:continue
    assert recovered,'SD reboot recovery timed out'
    result['tests']+=['digest rejection','path traversal rejection','final-file upload rejection','interrupted temporary cleanup','journal recovery after reboot','unchanged internal flash file list during SD writes']
Path(args.output).parent.mkdir(parents=True,exist_ok=True);Path(args.output).write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
