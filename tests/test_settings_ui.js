'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
class Element {
 constructor(){this.value='';this.children=[];this.dataset={};this.listeners={};this.disabled=false;this.hidden=false;}
 append(...children){this.children.push(...children);}
 replaceChildren(...children){this.children=children;}
 get options(){return this.children.flatMap(c=>c.children.length?c.children:[c]);}
 get selectedIndex(){return this.options.findIndex(o=>o.value===this.value);}
 addEventListener(n,h){this.listeners[n]=h;}
 setAttribute(n,v){this[n]=v;}
 removeAttribute(n){delete this[n];}
 remove(){this.removed=true;}
 focus(){} scrollIntoView(){this.scrolled=true;} click(){clicked.push(this.href);}
}
const clicked=[];const extras=require('../service/screen-extras.js');let activeExtras;
(async()=>{
 const html=fs.readFileSync('service/settings.html','utf8');
 const elements=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],new Element()]));
 for(const id of ['ha-token','mqtt-password','tmdb-token'])elements[id].disabled=true;
 elements['screen-form'].hidden=true;
 const tests=['home_assistant','mqtt','plex','tmdb'].map(target=>{const e=new Element();e.dataset.test=target;return e;});
 const replacements=['ha-token','mqtt-password','tmdb-token'].map(id=>{const e=new Element();e.dataset.replace=id;return e;});
 const panel={id:'panel-one',type:'esp32',name:'Living room display',url:'http://panel.test',node:'nowplaying_7',source_ids:null,modules:['media'],preferred_orientation:'portrait'};
 const initial={connections:{home_assistant:{url:'http://ha.test',token_configured:true},mqtt:{host:'mqtt.test',port:1883,username:'user',password_configured:true},plex:{server_url:'http://plex.test',token_configured:true},tmdb:{token_configured:false}},sources:[{id:'room',label:'Living room',music:{entity:'media_player.arc'},video:{entity:'media_player.tv',artwork_priority:'plex_first'}},{id:'htpc',label:'HTPC',music:null,video:{entity:'media_player.missing'}}],displays:[panel],display:panel};
 const writes=[],opened=[],copied=[],storage=new Map(),downloadBlobs=new Map(),revokeCallbacks=[];let installerAvailable=false,mode='success',pendingResolve,confirm=true,tabAvailable=false;
 class DownloadURL extends URL {
  static createObjectURL(blob){const url='blob:fixture-'+downloadBlobs.size;downloadBlobs.set(url,blob);return url;}
  static revokeObjectURL(url){downloadBlobs.delete(url);}
 }
 const ctx=vm.createContext({document:{body:new Element(),getElementById:id=>elements[id],createElement:()=>new Element(),createTextNode:text=>({textContent:text,children:[]}),querySelectorAll:s=>s==='[data-test]'?tests:replacements},location:{replace(){},origin:'http://test',hostname:'test'},window:{MediaWallScreenExtras:{mount:(host,options)=>{activeExtras={draft:structuredClone(options.display),collect:()=>extras.patch(activeExtras.draft),destroy(){}};return activeExtras;}},addEventListener(){},confirm:()=>confirm,open:(...args)=>{const result=tabAvailable?{location:{replace:href=>opened.push(['navigate',href])},close:()=>opened.push(['close'])}:null;opened.push(args);return result;}},localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},navigator:{clipboard:{writeText:async value=>copied.push(value)}},URL:DownloadURL,URLSearchParams,setInterval(){},setTimeout:(callback,delay)=>delay===60000?revokeCallbacks.push(callback):setTimeout(callback,delay),console,
 fetch:async(path,options)=>{
  let data={},ok=true;const body=options?.body?JSON.parse(options.body):null;
  if(options?.method==='POST')writes.push({path,body,headers:options.headers});
  if(path==='/api/auth/status')data={authenticated:true,csrf:'fixture-csrf',desktop_installer_available:installerAvailable};
  else if(path==='/api/settings/backup'){
   if(mode==='pending')await new Promise(r=>pendingResolve=r);
   ok=mode!=='failure';data=ok?{format:'media-wall-settings',backup_version:1,settings:{connections:{tmdb:{token:'saved-key-fixture'}}}}:{error:'Current administrator password is incorrect'};
  }else if(path==='/api/settings'){
   if(body&&mode==='failure'){ok=false;data={error:'Save failed'};}else data=structuredClone(initial);
  }else if(path==='/api/settings/media-players')data={players:[{entity:'media_player.arc',label:'Arc',available:true},{entity:'media_player.tv',label:'TV',available:false}]};
  else if(path==='/api/settings/test'){
   if(mode==='pending')await new Promise(r=>pendingResolve=r);
   ok=mode!=='failure';data=ok?{message:'Connection successful'}:{error:'Connection failed'};
  }else if(path==='/api/displays/status')data={'panel-one':{state:'ready'}};
  else if(path.endsWith('/link')){ok=mode!=='failure';data=ok?{path:'/wall/pair/'+path.split('/')[3]+'/fixture'}:{error:'Link unavailable'};}
  else if(path.endsWith('/launch'))data={code:'fixture-launch-code'};
  else if(path==='/api/displays'||path.endsWith('/update')){
   if(mode==='failure'){ok=false;data={error:'Screen save failed'};}
   else {const id=path==='/api/displays'?'new-screen':path.split('/')[3],display={...initial.displays.find(d=>d.id===id),...body,id};initial.displays=initial.displays.filter(d=>d.id!==display.id).concat(display);data={displays:structuredClone(initial.displays),display};}
  }else if(path.endsWith('/delete')){initial.displays=initial.displays.filter(d=>d.id!==path.split('/')[3]);data={displays:structuredClone(initial.displays)};}
  else if(path.endsWith('/reboot')||path==='/api/service/restart'){ok=mode!=='failure';data=ok?{ok:true}:{error:'Worker unavailable'};}
  return {status:ok?200:400,ok,json:async()=>data,blob:async()=>new Blob([JSON.stringify(data)],{type:'application/json'}),headers:{get:()=> 'attachment; filename="media-wall-settings-fixture.json"'}};
 }});
 vm.runInContext(fs.readFileSync('service/settings.js','utf8'),ctx);
 await new Promise(r=>setImmediate(r));
 const run=code=>vm.runInContext(code,ctx),json=code=>JSON.parse(run('JSON.stringify('+code+')'));
 assert.equal(elements['save-status'].textContent,undefined,'Initial load must not fail');
 assert.equal(elements['display-cards'].children.length,1);
 const githubUrl='https://github.com/DrWize/media-wall/releases';
 function checkDownloads(local){
  const help=elements['desktop-downloads'].children;
  const [panel,web]=elements['display-cards'].children;
  const actions=card=>card.children.find(child=>child.className==='screen-actions');
  assert.equal(actions(panel).children.length,1);
  const lists=[help];
  if(web)lists.push(actions(web).children[1].children);
  for(const links of lists){
   assert.equal(links.length,local?2:1);
   if(local)assert.equal(links[0].href,'/downloads/MediaWallDisplay-Setup.exe');
   const github=links.at(-1);
   assert.equal(github.href,githubUrl);
   assert.equal(github.target,'_blank');
   assert.equal(github.rel,'noopener noreferrer');
   assert.equal(github.textContent,'Choose a Windows installer on GitHub');
   assert.equal(links[0].className,'button-link');
  }
 }
 checkDownloads(false);assert.match(elements['desktop-installer-status'].textContent,/unavailable/);
 assert.equal(elements['watercan-duration'].value,30);assert.equal(elements['weather-duration'].value,30);
 initial.service={watercan_display_seconds:12,weather_display_seconds:47};await run('load()');
 assert.equal(elements['watercan-duration'].value,12);assert.equal(elements['weather-duration'].value,47);
 elements['watercan-duration'].value='60';elements['weather-duration'].value='90';
 assert.deepEqual(json('payload()').service,{watercan_display_seconds:60,weather_display_seconds:90});
 assert.equal(elements['connection-details-home_assistant'].open,false);
 assert.equal(elements['connection-details-tmdb'].open,true);
 assert.equal(elements['tmdb-token'].disabled,false);assert.equal(replacements[2].hidden,true);
 assert.equal(elements['tmdb-setup-notice'].hidden,false);
 elements['tmdb-setup-link'].onclick({preventDefault(){}});assert.equal(elements['connection-details-tmdb'].scrolled,true);
 assert.equal(elements['source-music'].value,'media_player.arc');assert.equal(elements['source-video'].value,'media_player.tv');
 assert.equal(elements['source-video'].children[2].label,'Unavailable players');
 elements['source-label'].value='Lounge';elements['source-select'].value='htpc';elements['source-select'].onchange();
 assert.equal(json('payload()').sources[0].label,'Lounge');assert.match(elements['source-video'].options.at(-1).textContent,/saved; not listed/);
 // The screen editor uses a separate draft; cancel never writes saved screens.
 run('editScreen(displays[0])');elements['display-name'].value='Draft name';elements['screen-form'].listeners.input();
 confirm=false;elements['cancel-screen'].onclick();assert.equal(elements['screen-form'].hidden,false);
 confirm=true;elements['cancel-screen'].onclick();assert.equal(elements['screen-form'].hidden,true);assert.equal(json('displays')[0].name,panel.name);
 run('editScreen(displays[0])');elements['display-orientation'].value='portrait_inverted';activeExtras.draft.modules=['media','watercan'];activeExtras.draft.plants_enabled=true;
 activeExtras.draft.idle_weather_entity='weather.home';
 await elements['screen-form'].onsubmit({preventDefault(){}});
 const saved=writes.find(x=>x.path==='/api/displays/panel-one/update');assert.equal(saved.body.preferred_orientation,'portrait_inverted');assert.deepEqual(saved.body.modules,['media','watercan']);assert.equal(saved.headers['X-CSRF-Token'],'fixture-csrf');
 assert.equal(json('sources')[0].label,'Lounge','Screen saves preserve unsaved source drafts');assert.equal(elements['save-screen'].disabled,false);
 assert.equal(saved.body.idle_weather_entity,'weather.home');
 run('editScreen(displays[0])');assert.equal(activeExtras.draft.idle_weather_entity,'weather.home');elements['cancel-screen'].onclick();
 elements['add-display'].onclick();elements['choose-browser'].onclick();assert.equal(elements['display-url'].required,false);assert.equal(elements['display-url'].disabled,true);
 elements['display-name'].value='iPad';elements['display-source-mode'].value='choose';elements['display-source-mode'].onchange();
 assert.throws(()=>run('validateScreen()'),/Choose at least one/);
 elements['display-sources'].children[0].children[0].checked=true;
 mode='failure';await elements['screen-form'].onsubmit({preventDefault(){}});assert.equal(elements['screen-save-status'].textContent,'Screen save failed');assert.equal(elements['display-name'].value,'iPad');assert.equal(elements['screen-form'].hidden,false);
 mode='success';await elements['screen-form'].onsubmit({preventDefault(){}});
 const created=writes.find(x=>x.path==='/api/displays');assert.deepEqual(created.body.source_ids,['room']);assert.equal(created.body.type,'web');assert.equal(elements['screen-form'].hidden,true);
 assert.equal(elements['screen-status'].children.at(-1).href,'http://test/wall/pair/new-screen/fixture','Blocked popups retain a usable link');
 // Opening existing screens performs no settings writes and reserves each tab immediately.
 const count=writes.filter(x=>x.path==='/api/settings'||x.path==='/api/displays'||x.path.endsWith('/update')).length;
 tabAvailable=true;await run('openBrowser(displays[1])');await run('openBrowser(displays[1])');assert.equal(opened.filter(x=>x[0]==='about:blank').length,3);assert.equal(opened.at(-1)[1],'http://test/wall/pair/new-screen/fixture');
 await run('copyDisplay(displays[1])');assert.equal(copied.at(-1),'http://test/wall/pair/new-screen/fixture');
 mode='failure';await run('openBrowser(displays[1])');assert.deepEqual(opened.at(-1),['close']);assert.equal(elements['screen-status'].textContent,'Link unavailable');mode='success';
 checkDownloads(false);
 await run('openDesktop(displays[1])');assert.equal(elements['desktop-setup'].hidden,false);assert.equal(writes.some(x=>x.path.endsWith('/launch')),false);
 await elements['launcher-installed'].onclick();assert.match(clicked.at(-1),/^mediawall:\/\/launch\?/);assert.match(clicked.at(-1),/display=new-screen/);
 assert.equal(writes.filter(x=>x.path==='/api/settings'||x.path==='/api/displays'||x.path.endsWith('/update')).length,count);
 await run('rebootDisplay(displays[0])');assert.equal(elements['screen-status'].textContent,'Reboot queued for Living room display.');
 mode='failure';await elements['restart-service'].onclick();assert.equal(elements['service-action-status'].textContent,'Worker unavailable');assert.equal(elements['restart-service'].disabled,false);mode='success';
 await tests[0].onclick();assert.equal(elements['connection-home_assistant'].dataset.state,'success');
 elements['ha-url'].listeners.input();assert.equal(elements['connection-home_assistant'].dataset.state,'neutral');
 mode='pending';const pending=tests[0].onclick();await new Promise(r=>setImmediate(r));elements['ha-url'].listeners.input();pendingResolve();await pending;assert.equal(elements['connection-home_assistant'].dataset.state,'neutral');mode='success';
 initial.connections.tmdb.token_configured=true;await run('load()');assert.equal(elements['tmdb-token'].value,'');assert.equal(elements['tmdb-token'].disabled,true);assert.equal(elements['connection-details-tmdb'].open,false);
 replacements[2].onclick();elements['tmdb-token'].value='replacement-draft';mode='failure';await elements['settings-form'].onsubmit({preventDefault(){}});assert.equal(elements['save-status'].textContent,'Save failed');assert.equal(elements['tmdb-token'].value,'replacement-draft');assert.equal(elements['tmdb-token'].disabled,false);
 mode='success';await elements['settings-form'].onsubmit({preventDefault(){}});assert.equal(elements['tmdb-token'].value,'');assert.equal(elements['tmdb-token'].disabled,true);
 const settingsWrites=writes.filter(x=>x.path==='/api/settings').length;
 elements['tmdb-token'].value='unsaved-key-fixture';elements['backup-password'].value='fixture-password';
 mode='pending';const backupPending=elements['backup-form'].onsubmit({preventDefault(){}});await new Promise(r=>setImmediate(r));
 assert.equal(elements['download-settings-backup'].disabled,true);pendingResolve();mode='success';await backupPending;
 const backupWrite=writes.find(x=>x.path==='/api/settings/backup');
 assert.deepEqual(backupWrite.body,{current_password:'fixture-password'});assert.equal(backupWrite.headers['X-CSRF-Token'],'fixture-csrf');
 const downloaded=JSON.parse(await downloadBlobs.get(clicked.at(-1)).text());assert.equal(downloaded.settings.connections.tmdb.token,'saved-key-fixture');
 assert.equal(writes.filter(x=>x.path==='/api/settings').length,settingsWrites,'Backup must not save draft settings');
 assert.equal(elements['tmdb-token'].value,'unsaved-key-fixture');assert.equal(elements['backup-password'].value,'');assert.equal(elements['download-settings-backup'].disabled,false);
 assert.equal(run('document.body.children.at(-1).download'),'media-wall-settings-fixture.json');assert.equal(run('document.body.children.at(-1).removed'),true);
 revokeCallbacks.pop()();assert.equal(downloadBlobs.size,0);
 const downloadCount=clicked.length;elements['backup-password'].value='wrong';mode='failure';await elements['backup-form'].onsubmit({preventDefault(){}});
 assert.equal(clicked.length,downloadCount);assert.match(elements['backup-status'].textContent,/password is incorrect/);assert.equal(elements['backup-password'].value,'');assert.equal(elements['download-settings-backup'].disabled,false);mode='success';
 await run('removeScreen(displays[1])');const deletes=writes.filter(x=>x.path.endsWith('/delete')).length;await run('removeScreen(displays[0])');assert.equal(writes.filter(x=>x.path.endsWith('/delete')).length,deletes);assert.equal(elements['screen-status'].textContent,'Keep at least one screen.');
 mode='success';installerAvailable=true;await run('load()');checkDownloads(true);assert.match(elements['desktop-installer-status'].textContent,/available/);
 console.log('Settings UI checks passed: screen cards, draft/save isolation, validation, browser/native launches, connections and secret replacement');
})().catch(error=>{console.error(error);process.exitCode=1;});
