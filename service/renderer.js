'use strict';
globalThis.MediaWallRenderer={mount(root,options={}){
const document=root.ownerDocument??globalThis.document;
const DisplayMenu=options.menu??globalThis.DisplayMenu;
const timingClock=()=>globalThis.performance?.now?.()??Date.now();
const timingLog=(event,start,fields={})=>(globalThis.PerformanceLogs?.record??(item=>console.info('[timing]',item)))({event,seconds:Number(((timingClock()-start)/1000).toFixed(4)),...fields});
let posterStarted=null;
const el=id=>root.getElementById?root.getElementById(id):root.querySelector('#'+id),displayId=options.displayId;
const endpoint=operation=>'/api/wall/'+encodeURIComponent(displayId)+'/'+operation;
const fetch=options.fetch??globalThis.fetch.bind(globalThis);
let disposed=false,artworkRun=0;
let selected=null,auto=true,hideTimer,rotationDeadline=Date.now()+15000,inflight=false,imageKey='',accessExpired=false;
let stateLoaded=false;
let controlsVisible=false,menuOpen=false,menuTimings=DisplayMenu.timings({});
let weatherEnabled=false,idleAutomatic=false,idleDeadline=0,idleStarted=0,manualPage=false;
const weatherUI=typeof WeatherUI==='undefined'?null:WeatherUI.create(el('weather-view'));
let moduleView='media',watercanEnabled=false,plantRequest=false,pageRun=null,movieRun=null;
const plantUI=typeof WatercanUI==='undefined'?null:WatercanUI.create(el('watercan-plants'),el('watercan-status'),'/api/wall/'+encodeURIComponent(displayId)+'/plant-thumbnail');
function selectModule(view,interacted=true,manual=interacted){
  if(view==='watercan'){globalThis.PageTimings?.cancel(pageRun);pageRun=globalThis.PageTimings?.begin('page');globalThis.PageTimings?.cancel(movieRun);movieRun=null;}else{globalThis.PageTimings?.cancel(pageRun);pageRun=null;}
  moduleView=view;
  manualPage=manual&&view!=='media';

  if(el('weather-view'))el('weather-view').hidden=view!=='weather';
  if(el('watercan-view'))el('watercan-view').hidden=view!=='watercan';el('artwork').hidden=view!=='media';
  el('idle').style.display=view==='media'?'':'none';el('overlay').hidden=true;
  el('module-media').setAttribute('aria-pressed',String(view==='media'));el('module-watercan').setAttribute('aria-pressed',String(view==='watercan'));
  if(view==='watercan')updatePlants();
  if(el('module-weather'))el('module-weather').setAttribute('aria-pressed',String(view==='weather'));
  if(view==='weather')weatherUI?.update('/api/wall/'+encodeURIComponent(displayId)+'/weather',true);
  idleStarted=Date.now();idleDeadline=idleStarted+(menuTimings[view+'_display_seconds']||30)*1000;
  if(interacted)showControls('info');else paintControls();
}
async function updatePlants(){if(!plantUI||plantRequest||accessExpired||!watercanEnabled)return;plantRequest=true;
  const started=timingClock();
  try{const response=await fetch('/api/wall/'+encodeURIComponent(displayId)+'/watercan');
    if(response.status===403){el('watercan-status').textContent='Watercan access unavailable';return;}
    if(!response.ok)throw new Error('Showing last known status — connection unavailable');
    const data=await response.json();timingLog('plants.browser_fetch',started);
    const result=plantUI.update(data);
    if(result&&!result.pending)globalThis.PageTimings?.ready(pageRun,result.images,result.degraded);
  }catch(error){el('watercan-status').textContent=error.message;}finally{plantRequest=false;}
}
function navigatePage(direction){
  const target=DisplayMenu.neighbour(moduleView,direction,DisplayMenu.pages(!!selected,watercanEnabled,weatherEnabled));
  if(!target){showControls('info');return;}
  controlsVisible=false;menuOpen=false;clearTimeout(hideTimer);selectModule(target,false,true);
}
const contentTap=DisplayMenu.contentTap(el('screen'),{blocked:()=>menuOpen||accessExpired,navigate:navigatePage,information:()=>showControls('info')});
if(el('module-weather'))el('module-weather').onclick=()=>selectModule('weather');
if(el('weather-view'))el('weather-view').onclick=contentTap;
if(plantUI||weatherUI){el('module-media').onclick=()=>selectModule(!selected?(watercanEnabled?'watercan':weatherEnabled?'weather':'media'):'media');el('module-watercan').onclick=()=>selectModule('watercan');}
function paintControls(){
  DisplayMenu.paintOverlay(el,controlsVisible,menuOpen,moduleView,el('media-details'),menuTimings);
  if(accessExpired)el('overlay').hidden=true;
  el('next').hidden=el('auto').hidden=moduleView!=='media'||accessExpired;
  DisplayMenu.paint(el,moduleView,!!plantUI&&watercanEnabled,weatherEnabled);
}
function showControls(mode='tap'){controlsVisible=true;menuOpen=mode==='controls'||((typeof mode!=='string'||mode==='tap')&&menuTimings.menu_interaction==='tap_menu');paintControls();clearTimeout(hideTimer);hideTimer=setTimeout(()=>{controlsVisible=false;menuOpen=false;paintControls();},menuTimings.menu_timeout_seconds*1000);}
function touchControls(){showControls(menuOpen?'controls':'info');}
if(el('screen-gear'))el('screen-gear').onclick=event=>{event.stopPropagation();showControls('controls');el('menu-close')?.focus?.();};
for(const id of ['menu-close','menu-dismiss'])if(el(id))el(id).onclick=event=>{event.stopPropagation();showControls('info');el('screen-gear')?.focus?.();};
const keydown=event=>{if(event.key==='Escape'&&menuOpen){event.stopPropagation();showControls('info');el('screen-gear')?.focus?.();}};
root.addEventListener?.('keydown',keydown);
if(el('screen-controls'))el('screen-controls').onclick=event=>{event.stopPropagation();touchControls();};
el('media-details').onclick=()=>showControls('info');
if(plantUI)el('watercan-view').onclick=contentTap;
el('idle').onclick=contentTap;
async function update(next=false){
  if(inflight||accessExpired||disposed)return;inflight=true;
  try{
    const query=new URLSearchParams({selected:selected||'',next:next?'1':'0'});
    const response=await fetch('/api/wall/'+encodeURIComponent(displayId)+'/state?'+query);
    if(response.status===403){accessExpired=true;watercanEnabled=false;weatherEnabled=false;if(el('weather-view'))el('weather-view').hidden=true;el('image').hidden=true;el('idle').hidden=false;el('idle').textContent='Open the display link again';if(plantUI){el('watercan-view').hidden=true;el('idle').style.display='';}paintControls();throw new Error('Display access expired or was replaced.');}
    if(!response.ok)throw new Error('Display unavailable. Retrying…');
    const data=await response.json();if(disposed)return;const source=data.selected;selected=source?.id||null;menuTimings=DisplayMenu.timings(data,menuTimings);if(!stateLoaded){rotationDeadline=Date.now()+menuTimings.source_rotation_seconds*1000;stateLoaded=true;}
    idleDeadline=idleStarted+(menuTimings[moduleView+'_display_seconds']||30)*1000;
    for(const item of data.sources||[])globalThis.PageTimings?.observe(item.timing_operation);
    watercanEnabled=(data.modules||[]).includes('watercan');weatherEnabled=!!data.weather_enabled;
    if(source&&idleAutomatic){idleAutomatic=false;selectModule('media',false);controlsVisible=false;}
    else if(source&&manualPage&&Date.now()>=idleDeadline&&!menuOpen){selectModule('media',false);controlsVisible=false;}
    else if(!source&&!data.stale&&(watercanEnabled||weatherEnabled)){if(!idleAutomatic){idleAutomatic=true;if(!manualPage)selectModule(watercanEnabled?'watercan':'weather',false);}else if(watercanEnabled&&weatherEnabled&&Date.now()>=idleDeadline&&!controlsVisible){selectModule(moduleView==='weather'?'watercan':'weather',false);}}
    if((!weatherEnabled&&moduleView==='weather')||(!watercanEnabled&&moduleView==='watercan'))selectModule(selected?'media':watercanEnabled?'watercan':weatherEnabled?'weather':'media',false);
    paintControls();
    el('title').textContent=source?.series_title||source?.title||data.display;if(options.setTitle)document.title=data.display;
    el('subtitle').textContent=source?.subtitle||'';
    el('status').textContent=DisplayMenu.progress(source,data.stale);
    if(el('display-warning')){el('display-warning').hidden=!data.stale;el('display-warning').textContent=data.stale?DisplayMenu.progress(source,true):'';}
    const operation=moduleView==='media'?source?.timing_operation:null;
    if(operation!==movieRun?.id){globalThis.PageTimings?.cancel(movieRun);movieRun=operation?globalThis.PageTimings?.begin('movie',operation):null;}
    if(!source)artworkRun++;el('idle').hidden=!!source;el('idle').textContent='Nothing playing';el('image').hidden=!source;
    if(source){const key=source.id+':'+(source.artwork_version||'');if(key!==imageKey){imageKey=key;el('image').hidden=true;posterStarted=timingClock();const run=++artworkRun;const url=await (options.artwork?options.artwork(source):endpoint('artwork')+'?'+new URLSearchParams({source:source.id,v:source.artwork_version||''}));if(!disposed&&run===artworkRun){el('image').src=url;el('image').hidden=false;}}}
    if(movieRun&&!el('image').hidden)globalThis.PageTimings?.ready(movieRun,[el('image')],data.stale);
    if(next)rotationDeadline=Date.now()+menuTimings.source_rotation_seconds*1000;
  }catch(error){if(!disposed){imageKey='';el('status').textContent=error.message;}}
  finally{inflight=false;}
}
el('artwork').onclick=contentTap;
el('next').onclick=()=>{touchControls();update(true);};
el('auto').onclick=()=>{auto=!auto;rotationDeadline=Date.now()+menuTimings.source_rotation_seconds*1000;el('auto').textContent='Auto: '+(auto?'on':'off');el('auto').setAttribute('aria-pressed',String(auto));touchControls();};
el('image').onload=()=>{if(posterStarted!==null){timingLog('poster.browser_detected_to_load',posterStarted);posterStarted=null;}};
el('image').onerror=()=>{if(disposed)return;if(posterStarted!==null){timingLog('poster.browser_detected_to_load',posterStarted,{outcome:'failed'});posterStarted=null;}imageKey='';el('status').textContent='Artwork unavailable. Retrying…';};
if(options.fullscreen!==false&&document.fullscreenEnabled){el('fullscreen').hidden=false;el('fullscreen').onclick=async()=>{touchControls();try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen();touchControls();}catch{el('status').textContent='Full screen unavailable. Use browser or Home Screen controls.';}};}
const interval=setInterval(()=>{const advance=auto&&Date.now()>=rotationDeadline;if(advance)rotationDeadline=Date.now()+menuTimings.source_rotation_seconds*1000;update(advance);if(moduleView==='weather'){weatherUI?.update('/api/wall/'+encodeURIComponent(displayId)+'/weather');weatherUI?.paint();}if(moduleView==='watercan'){updatePlants();plantUI?.paint();}},3000);
update();

return {dispose(){disposed=true;artworkRun++;clearInterval(interval);clearTimeout(hideTimer);root.removeEventListener?.('keydown',keydown);}};
}};
