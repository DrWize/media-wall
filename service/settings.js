"use strict";
const el=id=>document.getElementById(id);
let csrf='',selectedSource='',currentSource=null,sources=[],players=[],playersRequest=0,displays=[],currentDisplay=null;
async function api(path,options={}) {
  options.headers={...(options.headers||{}),'X-CSRF-Token':csrf};
  const response=await fetch(path,options);
  if(response.status===401){location.replace('/login');throw new Error('Authentication required');}
  const data=await response.json().catch(()=>({}));
  if(!response.ok) throw new Error(data.error||'Request failed');
  return data;
}
const post=(path,data)=>api(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
function renderPlayers(id,selected) {
  const select=el(id); select.replaceChildren();
  const empty=document.createElement('option');empty.value='';empty.textContent='None';select.append(empty);
  for(const available of [true,false]) {
    const group=document.createElement('optgroup');group.label=available?'Available players':'Unavailable players';
    for(const player of players.filter(p=>p.available===available)) {
      const option=document.createElement('option');option.value=player.entity;
      option.textContent=player.label+' ('+player.entity+')';group.append(option);
    }
    if(group.children.length)select.append(group);
  }
  if(selected&&!players.some(p=>p.entity===selected)) {
    const option=document.createElement('option');option.value=selected;
    option.textContent=selected+' (saved; not listed)';select.append(option);
  }
  select.value=selected||'';
}
function showSource(source) {
  selectedSource=source.id;currentSource=source;
  el('source-id').value=source.id;el('source-label').value=source.label;
  for(const slot of ['music','video'])renderPlayers('source-'+slot,source[slot]?.entity);
  el('plex-client-id').value=source.video?.plex_client_id||'';
  el('plex-client-id').disabled=!source.video;
  el('artwork-priority').value=source.video?.artwork_priority||'tmdb_first';
  el('music-artwork-priority').value=source.music?.music_artwork_priority||'album_first';
  el('remove-source').disabled=sources.length<=1;
}
function rememberSource() {
  const source=currentSource;if(!source)return;
  const oldId=source.id;
  source.id=el('source-id').value.trim();
  for(const display of displays)if(display.source_ids)display.source_ids=display.source_ids.map(id=>id===oldId?source.id:id);source.label=el('source-label').value.trim();
  for(const slot of ['music','video']) {
    const entity=el('source-'+slot).value,previous=source[slot];
    source[slot]=entity?{...(previous||{}),entity}:null;
    if(previous?.entity!==entity&&source[slot]){delete source[slot].kind;delete source[slot].plex_client_id;}
    if(slot==='video'&&previous?.entity!==entity)el('plex-client-id').value='';
  }
  if(source.video)source.video.plex_client_id=el('plex-client-id').value.trim();
  if(source.video)source.video.artwork_priority=el('artwork-priority').value;
  if(source.music)source.music.music_artwork_priority=el('music-artwork-priority').value;
  for(const label of el('display-sources').children)if(label.children[0].value===oldId)label.children[0].value=source.id;
  selectedSource=source.id;
}
function renderSources() {
  el('source-select').replaceChildren(...sources.map(s=>{
    const option=document.createElement('option');option.value=s.id;option.textContent=s.label||s.id;return option;
  }));el('source-select').value=selectedSource;
}
el('source-select').onchange=()=>{
  const next=sources[el('source-select').selectedIndex];rememberSource();showSource(next);renderSources();
};
el('add-source').onclick=()=>{
  rememberSource();let index=1;while(sources.some(s=>s.id==='source-'+index))index++;
  const source={id:'source-'+index,label:'New source',music:null,video:null};
  sources.push(source);showSource(source);renderSources();renderDisplaySources();markDirty();
};
el('remove-source').onclick=()=>{
  if(sources.length<=1)return;
  rememberDisplay();sources=sources.filter(s=>s!==currentSource);showSource(sources[0]);renderSources();renderDisplaySources();markDirty();
};
let dirty=false,screenDirty=false,savedDisplayIds=new Set(),savedSources=[],screenDraft=null,screenMode='browser',launchTarget=null,screenExtras=null;
function markDirty(event){if(event?.target?.id==='source-select')return;dirty=true;el('draft-status').textContent='Unsaved changes';}
window.addEventListener('beforeunload',event=>{if(dirty||screenDirty){event.preventDefault();event.returnValue='';}});
el('settings-form').addEventListener('input',markDirty);
el('settings-form').addEventListener('change',markDirty);
el('screen-form').addEventListener('input',()=>screenDirty=true);
el('screen-form').addEventListener('change',()=>screenDirty=true);
function button(text,action,className=''){
  const item=document.createElement('button');item.type='button';item.textContent=text;item.className=className;item.onclick=action;return item;
}
function launcherInstalled(){try{return localStorage.getItem('media-wall-launcher')==='installed';}catch{return false;}}
let localInstallerAvailable=false;
function installerLinks(){
  const github=document.createElement('a');
  github.href='https://github.com/DrWize/media-wall/releases';
  github.target='_blank';
  github.rel='noopener noreferrer';
  github.textContent='Choose a Windows installer on GitHub';
  github.title='GitHub sign-in may be required.';
  github.className='button-link';
  if(!localInstallerAvailable)return [github];
  const local=document.createElement('a');
  local.href='/downloads/MediaWallDisplay-Setup.exe';
  local.textContent='Download Windows installer from this server';
  local.className='button-link';
  github.className='installer-alternative';
  return [local,github];
}
function renderDisplayCards(){
  el('display-cards').replaceChildren(...displays.map(display=>{
    const card=document.createElement('article');card.className='display-card';card.dataset.displayId=display.id;
    const heading=document.createElement('h3');heading.textContent=display.name;
    const type=document.createElement('p');type.className='screen-type';type.textContent=display.type==='esp32'?'ESP32 panel':'Web display';
    const assignment=document.createElement('p');assignment.className='screen-assignment';assignment.textContent=display.source_ids==null?'All media sources':display.source_ids.map(id=>savedSources.find(s=>s.id===id)?.label||id).join(' · ');
    const actions=document.createElement('div');actions.className='screen-actions';
    actions.append(button('Open display window',()=>openDesktop(display),'primary'));
    if(display.type!=='esp32'){
      const downloads=document.createElement('div');downloads.className='screen-downloads';
      downloads.append(...installerLinks());
      actions.append(downloads);
    }
    const menu=document.createElement('details'),summary=document.createElement('summary');summary.textContent='Edit and options';
    const options=document.createElement('div');options.className='screen-options';
    options.append(button('Edit screen',()=>editScreen(display)),button('Open in browser',()=>openBrowser(display)),button('Copy display link',()=>copyDisplay(display)),button('Installation help',()=>showDesktopSetup(display)));
    if(display.type==='esp32'){
      const status=document.createElement('p');status.id='screen-panel-'+display.id;status.className='panel-status';status.setAttribute('role','status');status.textContent='Checking panel…';card.append(status);
      options.append(button('Reboot ESP32',()=>rebootDisplay(display)));
    }
    options.append(button('Replace display link',()=>replaceDisplayLink(display)),button('Remove screen',()=>removeScreen(display)));
    menu.append(summary,options);card.append(heading,type,assignment,actions,menu);return card;
  }));refreshDisplayStatus();
}
function renderDisplaySources(){
  el('display-sources').replaceChildren(...savedSources.map(source=>{
    const label=document.createElement('label'),input=document.createElement('input');input.type='checkbox';input.value=source.id;
    input.checked=screenDraft?.source_ids?.includes(source.id)||false;input.onchange=()=>screenDirty=true;
    label.append(input,document.createTextNode(source.label||source.id));return label;
  }));el('display-sources').hidden=el('display-source-mode').value!=='choose';
}
function rememberDisplay(){
  if(!screenDraft||el('screen-form').hidden)return;
  screenDraft.name=el('display-name').value.trim();
  if(screenExtras)Object.assign(screenDraft,screenExtras.collect());
  screenDraft.source_ids=el('display-source-mode').value==='all'?null:Array.from(el('display-sources').children).map(l=>l.children[0]).filter(i=>i.checked).map(i=>i.value);
  if(screenDraft.type==='esp32'){
    screenDraft.url=el('display-url').value.trim();screenDraft.node=el('display-node').value.trim();screenDraft.preferred_orientation=el('display-orientation').value||null;

  }
}
function displayFields(){
  const panel=screenDraft?.type==='esp32';el('esp32-fields').hidden=!panel;
  for(const id of ['display-url','display-node']){el(id).required=panel;el(id).disabled=!panel;}
}
function showDisplay(display){currentDisplay=display;renderDisplayCards();}
function discardScreen(){return !screenDirty||window.confirm('Discard unsaved screen changes?');}
function editScreen(display,mode='browser'){
  if(!discardScreen())return;
  currentDisplay=display.id?display:currentDisplay;screenDraft=JSON.parse(JSON.stringify(display));screenMode=mode;screenDirty=false;
  el('screen-chooser').hidden=true;el('screen-form').hidden=false;el('desktop-setup').hidden=true;
  el('screen-editor-title').textContent=display.id?'Edit '+display.name:'Add '+(mode==='desktop'?'desktop screen':display.type==='esp32'?'ESP32 panel':'browser screen');
  el('display-type').value=display.type;el('display-name').value=display.name;el('display-url').value=display.url||'';el('display-node').value=display.node||'';el('display-orientation').value=display.preferred_orientation||'';
  el('display-source-mode').value=display.source_ids==null?'all':'choose';
  screenExtras?.destroy();
  screenExtras=window.MediaWallScreenExtras.mount(el('screen-extras'),{display:screenDraft,
    api:path=>api(path),changed:()=>{screenDirty=true;}});
  for(const id of ['display-error','display-sources-error','display-url-error','display-node-error','screen-save-status'])el(id).textContent='';
  el('save-screen').textContent=display.id?'Save screen':mode==='desktop'?'Create and open':'Create screen';renderDisplaySources();displayFields();el('display-name').focus();
}
el('add-display').onclick=()=>{if(!discardScreen())return;screenDraft=null;screenDirty=false;el('screen-form').hidden=true;el('screen-chooser').hidden=false;el('desktop-setup').hidden=true;};
function newScreen(mode){
  let n=1;const base=mode==='desktop'?'Desktop':mode==='panel'?'Panel':'Browser';while(displays.some(d=>d.name===base+' '+n))n++;
  editScreen({name:base+' '+n,type:mode==='panel'?'esp32':'web',source_ids:currentDisplay?.source_ids==null?null:[...currentDisplay.source_ids]},mode);
}
el('choose-desktop').onclick=()=>newScreen('desktop');el('choose-browser').onclick=()=>newScreen('browser');el('choose-panel').onclick=()=>newScreen('panel');
el('cancel-chooser').onclick=()=>el('screen-chooser').hidden=true;
el('cancel-screen').onclick=()=>{if(discardScreen()){screenDirty=false;screenDraft=null;el('screen-form').hidden=true;}};
el('display-source-mode').onchange=()=>{el('display-sources').hidden=el('display-source-mode').value!=='choose';screenDirty=true;};
function validateScreen(){
  rememberDisplay();let error='';
  if(!screenDraft.name)error='Enter a screen name.';
  else if(displays.some(d=>d.id!==screenDraft.id&&d.name===screenDraft.name))error='Use a unique screen name.';
  else if(screenDraft.source_ids!==null&&!screenDraft.source_ids.length)error='Choose at least one media source.';
  if(error){el('screen-save-status').textContent=error;throw new Error(error);}
}
function acceptScreenSave(data){
  // Preserve source-renaming drafts when only a screen has been saved.
  const renames=new Map(savedSources.map((s,i)=>[s.id,sources[i]?.id||s.id]));
  displays=data.displays.map(d=>({...d,source_ids:d.source_ids?.map(id=>renames.get(id)||id)??null}));savedDisplayIds=new Set(displays.map(d=>d.id));
  currentDisplay=displays.find(d=>d.id===data.display?.id)||displays.find(d=>d.id===currentDisplay?.id)||displays[0];renderDisplayCards();
}
function screenPayload(draft){
  const editable=['name','type','node','url','source_ids','preferred_orientation','modules','plants_enabled','weather_enabled','idle_weather_entity','weather_location_name','home_id','room_id','follow_room','target','clock_timezone','weather_timezone'];
  return Object.fromEntries(editable.filter(key=>key in draft).map(key=>[key,draft[key]]));
}
el('screen-form').onsubmit=async event=>{
  event.preventDefault();const submit=el('save-screen');submit.disabled=true;
  try{
    validateScreen();const isNew=!screenDraft.id,mode=screenMode;
    const data=await post(isNew?'/api/displays':'/api/displays/'+encodeURIComponent(screenDraft.id)+'/update',screenPayload(screenDraft));
    acceptScreenSave(data);screenDirty=false;screenDraft=null;el('screen-form').hidden=true;el('screen-status').textContent='Screen saved.';
    if(isNew&&mode==='desktop')await openDesktop(data.display);else if(isNew&&mode==='browser')await openBrowser(data.display);
  }catch(error){el('screen-save-status').textContent=error.message;}finally{submit.disabled=false;}
};
async function removeScreen(display){
  if(displays.length<=1){el('screen-status').textContent='Keep at least one screen.';return;}
  if(!window.confirm('Remove '+display.name+'? Its display links will stop working.'))return;
  try{acceptScreenSave(await post('/api/displays/'+encodeURIComponent(display.id)+'/delete',{}));if(screenDraft?.id===display.id){screenDraft=null;screenDirty=false;el('screen-form').hidden=true;}el('screen-status').textContent='Screen removed.';}catch(error){el('screen-status').textContent=error.message;}
}
async function displayHref(display){const data=await post('/api/displays/'+encodeURIComponent(display.id)+'/link',{});return new URL(data.path,location.origin).href;}
async function openBrowser(display){
  // Reserve a tab synchronously so fetching the link cannot lose the user gesture.
  const tab=window.open('about:blank','_blank');if(tab)tab.opener=null;
  try{const href=await displayHref(display);if(tab)tab.location.replace(href);else{el('screen-status').replaceChildren();const link=document.createElement('a');link.href=href;link.target='_blank';link.rel='noopener';link.textContent='Open '+display.name+' in browser';el('screen-status').append(link);}}
  catch(error){if(tab)tab.close();el('screen-status').textContent=error.message;}
}
async function copyDisplay(display){try{await navigator.clipboard.writeText(await displayHref(display));el('screen-status').textContent=['localhost','127.0.0.1','[::1]'].includes(location.hostname)?'Link copied. For another device, use Admin at the server’s network address.':'Display link copied.';}catch{el('screen-status').textContent='Copy unavailable. Use Open in browser.';}}
async function replaceDisplayLink(display){if(!window.confirm('Replace access for '+display.name+'? Existing display windows and links will stop working.'))return;try{await post('/api/displays/'+encodeURIComponent(display.id)+'/replace-link',{});el('screen-status').textContent='Display access replaced. Open a new window or copy a new link.';}catch(error){el('screen-status').textContent=error.message;}}
function showDesktopSetup(display){launchTarget=display;el('desktop-setup').hidden=false;el('desktop-setup').scrollIntoView({block:'nearest'});}
async function openDesktop(display){
  currentDisplay=displays.find(d=>d.id===display.id)||currentDisplay;launchTarget=display;
  if(!launcherInstalled()){showDesktopSetup(display);return;}
  try{
    const data=await post('/api/displays/'+encodeURIComponent(display.id)+'/launch',{});
    const uri='mediawall://launch?'+new URLSearchParams({server:location.origin,display:display.id,code:data.code});
    const link=document.createElement('a');link.href=uri;link.click();
    el('screen-status').textContent='Display window requested. If it did not open, use Installation help or Open in browser.';
  }catch(error){el('screen-status').textContent=error.message;}
}
el('launcher-installed').onclick=()=>{try{localStorage.setItem('media-wall-launcher','installed');}catch{}el('desktop-setup').hidden=true;return openDesktop(launchTarget);};
el('setup-browser').onclick=()=>openBrowser(launchTarget);el('close-desktop-setup').onclick=()=>el('desktop-setup').hidden=true;
async function rebootDisplay(display){try{await post('/api/displays/'+encodeURIComponent(display.id)+'/reboot',{});el('screen-status').textContent='Reboot queued for '+display.name+'.';refreshDisplayStatus();}catch(error){el('screen-status').textContent=error.message;}}
async function refreshDisplayStatus(){
  if(!displays.some(d=>d.type==='esp32'))return;
  try{const statuses=await api('/api/displays/status');for(const display of displays){const status=el('screen-panel-'+display.id);if(status)status.textContent=({applying:'Applying…',ready:'Ready',retrying:'Reconnecting…'})[statuses[display.id]?.state]||'Panel status unavailable';}}catch{}
}
setInterval(refreshDisplayStatus,5000);
el('restart-service').onclick=async()=>{
  const button=el('restart-service');button.disabled=true;
  try{
    await post('/api/service/restart',{});
    el('service-action-status').textContent='Display worker restart requested. Reconnecting and redrawing with saved settings.';
  }catch(error){el('service-action-status').textContent=error.message;}
  finally{button.disabled=false;}
};
function validateDisplays(){rememberSource();}
const secretValue=id=>el(id).disabled?'':el(id).value;
function payload() {
  rememberSource();return {service:{watercan_display_seconds:Number(el('watercan-duration').value),weather_display_seconds:Number(el('weather-duration').value)},weather:{language:el('weather-language').value,clock_format:el('weather-clock').value},sources,connections:{
    home_assistant:{url:el('ha-url').value,token:secretValue('ha-token')},
    mqtt:{host:el('mqtt-host').value,port:Number(el('mqtt-port').value),username:el('mqtt-username').value,password:secretValue('mqtt-password')},
    plex:{server_url:el('plex-url').value},tmdb:{token:secretValue('tmdb-token')}
  },displays};
}
const connectionVersions={home_assistant:0,mqtt:0,plex:0,tmdb:0};
function connectionStatus(target,state,message) {
  const status=el('connection-'+target);status.dataset.state=state;status.textContent=message;status.hidden=message==='Not tested';
}
function setupConnections(connections) {
  const configured={home_assistant:!!(connections.home_assistant.url&&connections.home_assistant.token_configured),
    tmdb:!!connections.tmdb.token_configured,plex:!!(connections.plex.server_url&&connections.plex.token_configured),
    mqtt:!!(connections.mqtt.host&&(!connections.mqtt.username||connections.mqtt.password_configured))};
  for(const [target,ready] of Object.entries(configured)) {
    el('connection-details-'+target).open=!ready;
    el('connection-configured-'+target).textContent=ready?'Configured':'Not configured';
    el('connection-configured-'+target).dataset.configured=String(ready);
  }
  for(const [id,ready] of Object.entries({'ha-token':connections.home_assistant.token_configured,
    'mqtt-password':connections.mqtt.password_configured,'tmdb-token':connections.tmdb.token_configured})) {
    el(id).value='';el(id).disabled=!!ready;
    document.querySelectorAll('[data-replace]').forEach(button=>{
      if(button.dataset.replace===id){button.hidden=!ready;button.textContent='Replace';}
    });
  }
  el('ha-token-help').href=connections.home_assistant.url.replace(/\/$/,'')+'/profile';
  el('tmdb-setup-notice').hidden=configured.tmdb||!sources.some(source=>source.video&&(source.video.artwork_priority||'tmdb_first')==='tmdb_first');
}
el('tmdb-setup-link').onclick=event=>{
  event.preventDefault();const details=el('connection-details-tmdb');details.open=true;
  details.scrollIntoView({block:'start'});el('tmdb-token').focus({preventScroll:true});
};
function resetConnection(target){connectionVersions[target]++;connectionStatus(target,'neutral','Not tested');}
for(const [target,ids]of Object.entries({home_assistant:['ha-url','ha-token'],mqtt:['mqtt-host','mqtt-port','mqtt-username','mqtt-password'],plex:['plex-url'],tmdb:['tmdb-token']})) {
  for(const id of ids)el(id).addEventListener('input',()=>resetConnection(target));
}
document.querySelectorAll('[data-replace]').forEach(button=>button.onclick=()=>{
  const input=el(button.dataset.replace);input.disabled=false;input.value='';input.focus();button.textContent='Replacing';
  resetConnection({'ha-token':'home_assistant','mqtt-password':'mqtt','tmdb-token':'tmdb'}[button.dataset.replace]);
});
document.querySelectorAll('[data-test]').forEach(button=>button.onclick=async()=>{
  const target=button.dataset.test,version=connectionVersions[target];button.disabled=true;
  connectionStatus(target,'neutral','Testing…');
  try {
    await post('/api/settings/test',{target,settings:payload()});
    if(version===connectionVersions[target])connectionStatus(target,'success','Connection successful');
  }catch(error){if(version===connectionVersions[target])connectionStatus(target,'error',error.message);}
  finally{button.disabled=false;}
});
async function refreshPlayers() {
  const request=++playersRequest;el('players-status').textContent='Loading media players…';
  try {
    const data=await post('/api/settings/media-players',{connection:{url:el('ha-url').value,token:secretValue('ha-token')}});
    if(request!==playersRequest)return;
    const selected=['source-music','source-video'].map(id=>el(id).value);players=data.players;
    selected.forEach((value,index)=>renderPlayers(['source-music','source-video'][index],value));
    el('players-status').textContent=players.length+' media players loaded.';
  }catch(error){if(request===playersRequest)el('players-status').textContent=error.message;}
}
async function load() {
  const displayId=currentDisplay?.id,displayName=currentDisplay?.name;
  const auth=await fetch('/api/auth/status').then(r=>r.json());csrf=auth.csrf||'';
  localInstallerAvailable=!!auth.desktop_installer_available;
  el('desktop-downloads').replaceChildren(...installerLinks());
  el('desktop-installer-status').textContent=(localInstallerAvailable?'Windows installer available on this server. ':'Local installer unavailable. ')+'On GitHub, find a Windows Media Wall Display release and select MediaWallDisplay-Setup.exe under Assets. You may need to sign in.';
  if(!auth.authenticated){location.replace('/login');return;}
  const data=await api('/api/settings'),c=data.connections,d=data.display;
  if(!data.sources.length||!data.displays.length){location.replace('/setup');return;}
  el('watercan-duration').value=data.service?.watercan_display_seconds??30;
  el('weather-duration').value=data.service?.weather_display_seconds??30;
  el('weather-language').value=data.weather?.language||'sv';el('weather-clock').value=data.weather?.clock_format||'24h';
  el('ha-url').value=c.home_assistant.url;el('ha-status').textContent=c.home_assistant.token_configured?'Configured':'Missing';
  el('mqtt-host').value=c.mqtt.host;el('mqtt-port').value=c.mqtt.port;el('mqtt-username').value=c.mqtt.username;
  el('mqtt-status').textContent=c.mqtt.password_configured?'Configured':'Missing';
  savedSources=JSON.parse(JSON.stringify(data.sources));sources=data.sources;showSource(sources.find(s=>s.id===selectedSource)||sources[0]);renderSources();
  displays=data.displays||[d];savedDisplayIds=new Set(displays.map(item=>item.id).filter(Boolean));showDisplay(displays.find(item=>item.id===displayId||item.name===displayName)||displays[0]);
  el('plex-url').value=c.plex.server_url;el('plex-status').textContent=c.plex.token_configured?'Plex authorization configured.':'Plex is optional and not connected.';
  el('tmdb-status').textContent=c.tmdb.token_configured?'Configured':'Missing (optional)';
  setupConnections(c);
  await refreshPlayers();
}
el('settings-form').onsubmit=async event=>{
  event.preventDefault();el('save-status').textContent='Saving settings…';
  try {
    validateDisplays();await post('/api/settings',payload());dirty=false;el('draft-status').textContent='';el('save-status').textContent=displays.some(d=>d.type==='esp32')?'Settings saved. ESP32 panels apply changes in the background.':'Settings saved.';
    for(const id of ['ha-token','mqtt-password','tmdb-token']){el(id).value='';el(id).disabled=true;}
    document.querySelectorAll('[data-replace]').forEach(b=>b.textContent='Replace');await load();
  }catch(error){el('save-status').textContent=error.message;}
};
el('plex-signin').onclick=async()=>{
  resetConnection('plex');el('plex-status').textContent='Starting Plex sign-in…';
  try {
    const start=await post('/api/plex/signin/start',{});window.open(start.auth_url,'plex-auth','width=720,height=760');
    const deadline=Date.now()+600000;
    while(Date.now()<deadline){
      await new Promise(resolve=>setTimeout(resolve,2000));
      const status=await post('/api/plex/signin/status',{id:start.id});
      if(status.connected){resetConnection('plex');el('plex-status').textContent='Plex authorized. Test Plex to verify the server connection.';return;}
    }
    throw new Error('Plex sign-in expired');
  }catch(error){el('plex-status').textContent=error.message;}
};
el('backup-form').onsubmit=async event=>{
  event.preventDefault();
  const button=el('download-settings-backup');button.disabled=true;
  el('backup-status').textContent='Preparing backup…';
  let link;
  try {
    const response=await fetch('/api/settings/backup',{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},
      body:JSON.stringify({current_password:el('backup-password').value})});
    if(response.status===401){location.replace('/login');throw new Error('Authentication required');}
    if(!response.ok){const data=await response.json().catch(()=>({}));throw new Error(data.error||'Backup failed');}
    const blob=await response.blob(),url=URL.createObjectURL(blob);
    link=document.createElement('a');link.href=url;
    const filename=/filename="([A-Za-z0-9._-]+)"/.exec(response.headers.get('Content-Disposition')||'');
    link.download=filename?filename[1]:'media-wall-settings.json';
    document.body.append(link);link.click();
    setTimeout(()=>URL.revokeObjectURL(url),60000);
    el('backup-status').textContent='Backup download started. Keep the file private: it contains saved credentials.';
  }catch(error){el('backup-status').textContent=error.message;}
  finally{if(link)link.remove();el('backup-password').value='';button.disabled=false;}
};
el('password-form').onsubmit=async event=>{
  event.preventDefault();try {
    await post('/api/auth/password',{current_password:el('current-password').value,new_password:el('new-password').value});location.replace('/login');
  }catch(error){el('password-status').textContent=error.message;}
};
el('logout').onclick=async()=>{if(dirty&&!window.confirm('Discard unsaved changes and log out?'))return;dirty=false;await post('/api/auth/logout',{});location.replace('/login');};
el('refresh-players').onclick=refreshPlayers;el('ha-url').onchange=refreshPlayers;el('ha-token').onchange=refreshPlayers;
load().catch(error=>{el('save-status').textContent=error.message;});
