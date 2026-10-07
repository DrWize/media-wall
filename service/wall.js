'use strict';
const timingClock=()=>globalThis.performance?.now?.()??Date.now();
const timingLog=(event,start,fields={})=>(globalThis.PerformanceLogs?.record??(item=>console.info('[timing]',item)))({event,seconds:Number(((timingClock()-start)/1000).toFixed(4)),...fields});
let posterStarted=null;
const el=id=>document.getElementById(id),displayId=location.pathname.split('/')[2];
let selected=null,auto=true,hideTimer,rotationDeadline=Date.now()+15000,inflight=false,imageKey='',accessExpired=false;
let stateLoaded=false;
let controlsVisible=false,menuTimings=DisplayMenu.timings({});
let weatherEnabled=false,idleAutomatic=false,idleDeadline=0;
const weatherUI=typeof WeatherUI==='undefined'?null:WeatherUI.create(el('weather-view'));
let moduleView='media',watercanEnabled=false,plantRequest=false,pageRun=null,movieRun=null;
const plantUI=typeof WatercanUI==='undefined'?null:WatercanUI.create(el('watercan-plants'),el('watercan-status'),'/api/wall/'+encodeURIComponent(displayId)+'/plant-thumbnail');
function selectModule(view,interacted=true){
  if(view==='watercan'){globalThis.PageTimings?.cancel(pageRun);pageRun=globalThis.PageTimings?.begin('page');globalThis.PageTimings?.cancel(movieRun);movieRun=null;}else{globalThis.PageTimings?.cancel(pageRun);pageRun=null;}
  moduleView=view;

  if(el('weather-view'))el('weather-view').hidden=view!=='weather';
  if(el('watercan-view'))el('watercan-view').hidden=view!=='watercan';el('artwork').hidden=view!=='media';
  el('idle').style.display=view==='media'?'':'none';el('overlay').hidden=true;
  el('module-media').setAttribute('aria-pressed',String(view==='media'));el('module-watercan').setAttribute('aria-pressed',String(view==='watercan'));
  if(view==='watercan')updatePlants();
  if(el('module-weather'))el('module-weather').setAttribute('aria-pressed',String(view==='weather'));
  if(view==='weather')weatherUI?.update('/api/wall/'+encodeURIComponent(displayId)+'/weather',true);
  idleDeadline=Date.now()+30000;
  if(interacted)showControls();else paintControls();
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
if(el('module-weather'))el('module-weather').onclick=()=>selectModule('weather');
if(el('weather-view'))el('weather-view').onclick=showControls;
if(plantUI||weatherUI){el('module-media').onclick=()=>selectModule(!selected?(watercanEnabled?'watercan':weatherEnabled?'weather':'media'):'media');el('module-watercan').onclick=()=>selectModule('watercan');}
function paintControls(){
  el('overlay').hidden=!controlsVisible;
  el('media-details').hidden=moduleView!=='media';
  el('next').hidden=el('auto').hidden=moduleView!=='media'||accessExpired;
  DisplayMenu.paint(el,moduleView,!!plantUI&&watercanEnabled,weatherEnabled);
}
function showControls(){controlsVisible=true;paintControls();clearTimeout(hideTimer);hideTimer=setTimeout(()=>{controlsVisible=false;paintControls();},menuTimings.menu_timeout_seconds*1000);}
if(plantUI)el('watercan-view').onclick=showControls;
async function update(next=false){
  if(inflight||accessExpired)return;inflight=true;
  try{
    const query=new URLSearchParams({selected:selected||'',next:next?'1':'0'});
    const response=await fetch('/api/wall/'+encodeURIComponent(displayId)+'/state?'+query);
    if(response.status===403){accessExpired=true;watercanEnabled=false;weatherEnabled=false;if(el('weather-view'))el('weather-view').hidden=true;el('image').hidden=true;el('idle').hidden=false;el('idle').textContent='Open the display link again';if(plantUI){el('watercan-view').hidden=true;el('idle').style.display='';}paintControls();throw new Error('Display access expired or was replaced.');}
    if(!response.ok)throw new Error('Display unavailable. Retrying…');
    const data=await response.json(),source=data.selected;selected=source?.id||null;menuTimings=DisplayMenu.timings(data,menuTimings);if(!stateLoaded){rotationDeadline=Date.now()+menuTimings.source_rotation_seconds*1000;stateLoaded=true;}
    for(const item of data.sources||[])globalThis.PageTimings?.observe(item.timing_operation);
    watercanEnabled=(data.modules||[]).includes('watercan');weatherEnabled=!!data.weather_enabled;
    if(source&&idleAutomatic){idleAutomatic=false;selectModule('media',false);controlsVisible=false;}
    else if(!source&&!data.stale&&(watercanEnabled||weatherEnabled)){if(!idleAutomatic){idleAutomatic=true;selectModule(watercanEnabled?'watercan':'weather',false);}else if(watercanEnabled&&weatherEnabled&&Date.now()>=idleDeadline&&!controlsVisible){selectModule(moduleView==='weather'?'watercan':'weather',false);}}
    if(!weatherEnabled&&moduleView==='weather')selectModule('media',false);
    if(plantUI&&!watercanEnabled&&moduleView==='watercan')selectModule('media',false);
    paintControls();
    el('title').textContent=source?.title||data.display;document.title=data.display;
    el('subtitle').textContent=source?.subtitle||'';
    el('status').textContent=data.stale?'Home Assistant unavailable—showing last known media.':source?.state==='paused'?'Paused':'';
    const operation=moduleView==='media'?source?.timing_operation:null;
    if(operation!==movieRun?.id){globalThis.PageTimings?.cancel(movieRun);movieRun=operation?globalThis.PageTimings?.begin('movie',operation):null;}
    el('idle').hidden=!!source;el('idle').textContent='Nothing playing';el('image').hidden=!source;
    if(source){const key=source.id+':'+(source.artwork_version||'');if(key!==imageKey){imageKey=key;posterStarted=timingClock();el('image').src='/api/wall/'+encodeURIComponent(displayId)+'/artwork?'+new URLSearchParams({source:source.id,v:source.artwork_version||''});}}
    if(movieRun&&!el('image').hidden)globalThis.PageTimings?.ready(movieRun,[el('image')],data.stale);
    if(next)rotationDeadline=Date.now()+menuTimings.source_rotation_seconds*1000;
  }catch(error){el('status').textContent=error.message;}
  finally{inflight=false;}
}
el('artwork').onclick=showControls;
el('next').onclick=()=>{showControls();update(true);};
el('auto').onclick=()=>{auto=!auto;rotationDeadline=Date.now()+menuTimings.source_rotation_seconds*1000;el('auto').textContent='Auto: '+(auto?'on':'off');el('auto').setAttribute('aria-pressed',String(auto));showControls();};
el('image').onload=()=>{if(posterStarted!==null){timingLog('poster.browser_detected_to_load',posterStarted);posterStarted=null;}};
el('image').onerror=()=>{if(posterStarted!==null){timingLog('poster.browser_detected_to_load',posterStarted,{outcome:'failed'});posterStarted=null;}imageKey='';el('status').textContent='Artwork unavailable. Retrying…';};
if(document.fullscreenEnabled){el('fullscreen').hidden=false;el('fullscreen').onclick=async()=>{showControls();try{if(document.fullscreenElement)await document.exitFullscreen();else await document.documentElement.requestFullscreen();showControls();}catch{el('status').textContent='Full screen unavailable. Use browser or Home Screen controls.';}};}
setInterval(()=>{const advance=auto&&Date.now()>=rotationDeadline;if(advance)rotationDeadline=Date.now()+menuTimings.source_rotation_seconds*1000;update(advance);if(moduleView==='weather'){weatherUI?.update('/api/wall/'+encodeURIComponent(displayId)+'/weather');weatherUI?.paint();}if(moduleView==='watercan'){updatePlants();plantUI?.paint();}},3000);
update();
