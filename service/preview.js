'use strict';
const timingClock=()=>globalThis.performance?.now?.()??Date.now();
let posterStarted=null,movieRun=null;
function posterTiming(outcome){if(posterStarted!==null){(globalThis.PerformanceLogs?.record??(item=>console.info('[timing]',item)))({event:'poster.preview_detected_to_load',seconds:Number(((timingClock()-posterStarted)/1000).toFixed(4)),outcome});posterStarted=null;}}
const el = id => document.getElementById(id);
let selected = null, auto = true, hideTimer, rotationTimer, revision = 0;
let dimensions = [480, 800], current = null, captureUrl = null;
let csrf = '', artworkFailed = false, artworkRetry = 0, stale = false;
let pollTimer, panelsTimer;
let menuTimings=DisplayMenu.timings({}),controlsVisible=false,menuOpen=false,moduleView='media',plantsEnabled=false,weatherEnabled=false,idleAutomatic=false,idleDeadline=0,idleStarted=0,manualPage=false;
const weatherUI=typeof WeatherUI==='undefined'?null:WeatherUI.create(el('weather-view'));
const plantUI=typeof WatercanUI==='undefined'?null:WatercanUI.create(el('watercan-plants'),el('watercan-status'),'/api/watercan/thumbnail');
let plantsInflight=false;
function paintControls(){
  DisplayMenu.paintOverlay(el,controlsVisible,menuOpen,moduleView,document.querySelector('#overlay .metadata'),menuTimings);
  if(!selected)document.querySelector('#overlay .metadata').hidden=true;
  el('next').hidden=el('auto').hidden=moduleView!=='media';
  DisplayMenu.paint(el,moduleView,plantsEnabled,weatherEnabled);
}
function weatherUrl(){return '/api/weather?'+new URLSearchParams({display_id:el('preview-display').value});}
async function updatePlants(){
  if(!plantUI||plantsInflight||!plantsEnabled)return;
  plantsInflight=true;
  try{const response=await fetch('/api/watercan');if(!response.ok)throw Error('Plants unavailable. Showing last known status.');plantUI.update(await response.json());}
  catch(error){el('watercan-status').textContent=error.message;}
  finally{plantsInflight=false;}
}
function selectModule(view,interacted=true,manual=interacted){
  moduleView=view;
  manualPage=manual&&view!=='media';
  el('watercan-view').hidden=view!=='watercan';el('weather-view').hidden=view!=='weather';
  el('artwork').hidden=view!=='media';el('idle').style.display=view==='media'?'':'none';
  idleStarted=Date.now();idleDeadline=idleStarted+(menuTimings[view+'_display_seconds']||30)*1000;
  if(view==='watercan')updatePlants();if(view==='weather')weatherUI?.update(weatherUrl(),true);
  if(interacted)reveal('info');else paintControls();
}
for(const view of ['media','watercan','weather'])el('module-'+view).onclick=()=>selectModule(view==='media'&&!selected?(plantsEnabled?'watercan':weatherEnabled?'weather':'media'):view);
function navigatePage(direction){
  const target=DisplayMenu.neighbour(moduleView,direction,DisplayMenu.pages(!!selected,plantsEnabled,weatherEnabled));
  if(!target){reveal('info');return;}
  controlsVisible=false;menuOpen=false;clearTimeout(hideTimer);selectModule(target,false,true);
}
const contentTap=DisplayMenu.contentTap(el('screen'),{blocked:()=>menuOpen,navigate:navigatePage,information:()=>reveal('info')});
el('watercan-view').onclick=el('weather-view').onclick=el('idle').onclick=contentTap;
if(document.fullscreenEnabled){el('fullscreen').hidden=false;el('fullscreen').onclick=async()=>{touchControls();try{if(document.fullscreenElement)await document.exitFullscreen();else await el('screen').requestFullscreen();}catch{el('status').textContent='Full screen unavailable';}};}

try { el('mode').value = localStorage.getItem('media-wall-mode') === 'panel' ? 'panel' : 'browser'; } catch {}
const browserView = () => el('mode').value === 'browser';
function artworkUrl(source, size = dimensions, browser = browserView()) {
  const kind = el('content').value;
  const version = current?.artwork_version || '';
  return browser ? '/api/artwork/original?' + new URLSearchParams({source, kind, version})
    : '/api/artwork?' + new URLSearchParams({source, kind, version, width: size[0], height: size[1]});
}
function refreshArtwork() {
  if (!current) return;
  const url = artworkUrl(current.id);
  if (artworkFailed) {
    artworkFailed = false;
    posterStarted=timingClock();
    el('image').src = url + '&retry=' + (++artworkRetry);
  } else if (el('image').getAttribute('src')?.split('&retry=')[0] !== url) {posterStarted=timingClock();el('image').src = url;}
}
function showArtworkInfo(media) {
  el('artwork-info').hidden = !media;
  if (!media) return;
  el('artwork-provider').textContent = media.artwork_provider || (el('content').value === 'live' ? 'Home Assistant' : 'Simulation');
  const tmdb = el('tmdb-link');
  tmdb.hidden = !media.tmdb_url;
  if (media.tmdb_url) tmdb.href = media.tmdb_url;
  const original = el('original-link');
  original.href = media.artwork_public_url || ('/api/artwork/original?' + new URLSearchParams({source:media.id,kind:el('content').value,version:media.artwork_version||''}));
  original.textContent = media.artwork_public_url ? 'Open original poster' : 'Open original artwork';
}
function exportSize() {
  return browserView() ? [Math.max(1, Math.round(el('screen').clientWidth)), Math.max(1, Math.round(el('screen').clientHeight))] : [...dimensions];
}
function showSize() {
  const [width, height] = exportSize();
  const source = el('content').value === 'live' ? 'Live media' : 'Simulation';
  const state = current?.state === 'paused' ? ' · Paused' : '';
  el('status').textContent = `${width} × ${height} · ${browserView() ? 'Browser view' : 'Panel preview'} · ${source}${state}${stale ? ' · Data stale, reconnecting' : ''}`;
}
function reveal(mode='tap') {
  controlsVisible=true;menuOpen=mode==='controls'||((typeof mode!=='string'||mode==='tap')&&menuTimings.menu_interaction==='tap_menu');paintControls();
  clearTimeout(hideTimer);
  hideTimer=setTimeout(()=>{controlsVisible=false;menuOpen=false;paintControls();},menuTimings.menu_timeout_seconds*1000);
}
function touchControls(){reveal(menuOpen?'controls':'info');}
if(el('screen-gear'))el('screen-gear').onclick=event=>{event.stopPropagation();reveal('controls');el('menu-close')?.focus?.();};
for(const id of ['menu-close','menu-dismiss'])if(el(id))el(id).onclick=event=>{event.stopPropagation();reveal('info');el('screen-gear')?.focus?.();};
document.addEventListener?.('keydown',event=>{if(event.key==='Escape'&&menuOpen){event.stopPropagation();reveal('info');el('screen-gear')?.focus?.();}});
if(el('screen-controls'))el('screen-controls').onclick=event=>{event.stopPropagation();touchControls();};
document.querySelector('#overlay .metadata').onclick=()=>reveal('info');
function schedule() {
  if (auto && !rotationTimer) rotationTimer = setTimeout(() => { rotationTimer = null; update(true, false); }, menuTimings.source_rotation_seconds*1000);
}
function poll() {
  clearTimeout(pollTimer);
  pollTimer = setTimeout(() => update(false, false), 3000);
}
el('image').onerror = () => { posterTiming('failed'); artworkFailed = true; el('status').textContent = 'Artwork unavailable. Retrying automatically.'; };
el('image').onload = () => { posterTiming('ok'); artworkFailed = false; showSize(); };
async function update(next = false, showMenu = true) {
  const request = ++revision;
  const query = new URLSearchParams({kind: el('content').value, scenario: el('scenario').value, selected: selected || '', next: next ? '1' : '0'});
  if(el('content').value==='live'&&el('preview-display').value)query.set('display_id',el('preview-display').value);
  try {
    const response = await fetch('/api/preview?' + query);
    if(response.status===404&&query.has('display_id')){el('preview-display').value='';try{localStorage.removeItem('media-wall-preview-display');}catch{}el('display-notice').textContent='Display was removed. Showing all sources.';return update(false,false);}
    if (response.status === 401) { location.replace('/login'); return; }
    if (!response.ok) throw new Error('Preview unavailable');
    const data = await response.json();
    if (request !== revision) return;
    if(data.kind==='live')for(const source of data.sources)globalThis.PageTimings?.observe(source.timing_operation);
    menuTimings=DisplayMenu.timings(data,menuTimings);
    idleDeadline=idleStarted+(menuTimings[moduleView+'_display_seconds']||30)*1000;
    selected = data.selected?.id || null;
    el('source').replaceChildren(...data.sources.map(s => new Option(s.label, s.id)));
    el('source').disabled = !selected;
    el('source').value = selected || '';
    el('idle').hidden = !!selected;
    el('image').hidden = !selected;
    current = data.selected;
    plantsEnabled=data.kind==='live'&&(data.modules||[]).includes('watercan');weatherEnabled=data.kind==='live'&&!!data.weather_enabled;
    if(selected&&idleAutomatic){idleAutomatic=false;selectModule('media',false);controlsVisible=false;}
    else if(selected&&manualPage&&Date.now()>=idleDeadline&&!menuOpen){selectModule('media',false);controlsVisible=false;}
    else if(!selected&&!data.stale&&(plantsEnabled||weatherEnabled)){
      if(!idleAutomatic){idleAutomatic=true;if(!manualPage)selectModule(plantsEnabled?'watercan':'weather',false);}
      else if(plantsEnabled&&weatherEnabled&&Date.now()>=idleDeadline&&!controlsVisible)selectModule(moduleView==='weather'?'watercan':'weather',false);
    }
    if((moduleView==='weather'&&!weatherEnabled)||(moduleView==='watercan'&&!plantsEnabled))selectModule(selected?'media':plantsEnabled?'watercan':weatherEnabled?'weather':'media',false);
    if(moduleView==='weather'){weatherUI?.update(weatherUrl());weatherUI?.paint();}
    if(moduleView==='watercan'){updatePlants();plantUI?.paint();}
    paintControls();
    const operation=data.kind==='live'?current?.timing_operation:null;
    if(operation!==movieRun?.id){globalThis.PageTimings?.cancel(movieRun);movieRun=operation?globalThis.PageTimings?.begin('movie',operation):null;}
    stale = data.kind === 'live' && !!data.stale;
    showArtworkInfo(current);
    resize();
    if (selected) {
      refreshArtwork();
      el('title').textContent = data.selected.series_title || data.selected.title || '';
      const facts = [data.selected.artist, data.selected.album,
        data.selected.season != null && data.selected.episode != null ? `S${data.selected.season} E${data.selected.episode}` : '',
        data.selected.episode_title, data.selected.year, data.selected.genre].filter(Boolean);
      el('subtitle').textContent = facts.join(' · ') || data.selected.subtitle || '';
      el('label').textContent = data.selected.label || '';
      if(el('media-status'))el('media-status').textContent=DisplayMenu.progress(data.selected,stale);
    }
    if(movieRun)globalThis.PageTimings?.ready(movieRun,[el('image')],stale);
    showSize();
    if (showMenu) reveal();
  } catch (error) {
    if (request === revision) el('status').textContent = 'Preview unavailable. Retrying automatically.';
  } finally { if (request === revision) { schedule(); poll(); } }
}
el('preview-display').onchange=()=>{try{localStorage.setItem('media-wall-preview-display',el('preview-display').value);}catch{}el('display-notice').textContent='';selected=null;current=null;idleAutomatic=false;selectModule('media',false);clearTimeout(rotationTimer);rotationTimer=null;update(false,false);};
el('artwork').onclick = contentTap;
el('next').onclick = () => {touchControls();clearTimeout(rotationTimer);rotationTimer=null;update(true,false);};
el('auto').onclick = () => {
  auto = !auto;
  clearTimeout(rotationTimer); rotationTimer = null;
  el('auto').textContent = `Auto: ${auto ? 'on' : 'off'}`;
  el('auto').setAttribute('aria-pressed', String(auto));
  touchControls(); schedule();
};
el('source').onchange = () => { selected = el('source').value; update(); };
el('scenario').onchange = () => update();
el('content').onchange = () => { selected = null; current = null;idleAutomatic=false;el('preview-display').disabled=el('content').value!=='live';selectModule('media',false); el('simulation-settings').hidden = el('content').value !== 'simulation'; update(); };
el('simulation-settings').hidden = el('content').value !== 'simulation';
el('resolution').onchange = () => {
  el('custom').hidden = el('resolution').value !== 'custom';
  if (!el('custom').hidden) return;
  dimensions = el('resolution').value.split(',').map(Number); update();
};
el('apply').onclick = () => {
  if (![el('width'), el('height')].every(input => input.reportValidity() && input.value !== '')) return;
  dimensions = [Number(el('width').value), Number(el('height').value)]; update();
};
function resize() {
  const [width, height] = dimensions;
  const stage = document.querySelector('.stage');
  const browser = browserView();
  stage.classList.toggle('browser-view', browser);
  const scale = el('view').value === 'actual' ? 1 : Math.min(1, stage.clientWidth / width, stage.clientHeight / height);
  el('screen').style.width = `${browser ? stage.clientWidth : width * scale}px`;
  el('screen').style.height = `${browser ? stage.clientHeight : height * scale}px`;
  showSize();
}
el('view').onchange = resize;
el('mode').onchange = () => {
  try { localStorage.setItem('media-wall-mode', el('mode').value); } catch {}
  el('panel-settings').hidden = browserView();
  resize(); refreshArtwork(); reveal();
};
el('panel-settings').hidden = browserView();
new ResizeObserver(resize).observe(document.querySelector('.stage'));
async function initialize() {
  const auth = await fetch('/api/auth/status').then(response => response.json());
  if (!auth.authenticated) { location.replace('/login'); return; }
  csrf = auth.csrf || '';
  if(!el('preview-display').children.length||el('preview-display').children.length===1){
    const response=await fetch('/api/settings');
    if(response.ok){const settings=await response.json();const displays=settings.displays||[];
      el('preview-display').replaceChildren(new Option('All sources',''),...displays.map(d=>new Option(d.name,d.id)));
      try{const saved=localStorage.getItem('media-wall-preview-display');if(displays.some(d=>d.id===saved))el('preview-display').value=saved;else if(saved)el('display-notice').textContent='Display was removed. Showing all sources.';}catch{}
    }
  }
  el('preview-display').disabled=el('content').value!=='live';
  await update(false,false);
}
function start() {
  initialize().catch(() => {
    el('status').textContent = 'Preview unavailable. Retrying automatically.';
    clearTimeout(pollTimer); pollTimer = setTimeout(start, 3000);
  });
}
start();

function download(blob, name) {
  const url = URL.createObjectURL(blob), link = document.createElement('a');
  link.href = url; link.download = name; link.click();
  setTimeout(() => URL.revokeObjectURL(url), 60000);
}
el('export').onclick = async () => {
  const [width, height] = exportSize();
  const browser = browserView();
  const media = current;
  const canvas = document.createElement('canvas');
  canvas.width = width; canvas.height = height;
  const ctx = canvas.getContext('2d');
  ctx.fillStyle = '#08090b'; ctx.fillRect(0, 0, width, height);
  el('export').disabled = true;
  try {
    if (media) {
      const image = new Image();
      image.src = artworkUrl(media.id, [width, height], browser);
      await image.decode();
      const scale = Math.min(width / image.naturalWidth, height / image.naturalHeight);
      const fittedWidth = image.naturalWidth * scale, fittedHeight = image.naturalHeight * scale;
      ctx.drawImage(image, (width - fittedWidth) / 2, (height - fittedHeight) / 2, fittedWidth, fittedHeight);
    } else {
      ctx.fillStyle = '#edf0f5'; ctx.textAlign = 'center';
      ctx.font = `${Math.max(14, Math.min(width, height) / 20)}px sans-serif`;
      ctx.fillText('Nothing playing', width / 2, height / 2, width - 24);
    }
    canvas.toBlob(blob => {
      if (blob) download(blob, `media-wall-${media?.id || 'idle'}-${width}x${height}.png`);
    }, 'image/png');
    el('status').textContent = `Exported ${width} × ${height} artwork PNG (without controls).`;
  } catch { el('status').textContent = 'PNG export failed. Try again.'; }
  finally { el('export').disabled = false; }
};
async function loadPanels() {
  try {
    const response = await fetch('/api/panels');
    if (!response.ok) throw new Error();
    const panels = await response.json();
    const previous = el('panel').value;
    el('panel').replaceChildren(...panels.map(p => new Option(p.name, p.id)));
    if (panels.some(panel => panel.id === previous)) el('panel').value = previous;
    el('capture').disabled = !panels.length;
    el('capture-status').textContent = panels.length ? 'Read-only screenshot on request.' : 'No physical panels in preview-only mode.';
  } catch { el('capture-status').textContent = 'Panel list unavailable. Retrying automatically.'; }
}
el('capture').onclick = async () => {
  el('capture').disabled = true;
  el('capture-status').textContent = 'Capturing panel…';
  try {
    const response = await fetch('/api/panel-capture?' + new URLSearchParams({panel: el('panel').value}));
    if (!response.ok) throw new Error();
    const blob = await response.blob();
    if (captureUrl) URL.revokeObjectURL(captureUrl);
    captureUrl = URL.createObjectURL(blob);
    el('capture-image').src = captureUrl;
    el('capture-download').href = captureUrl;
    el('capture-download').hidden = false;
    el('capture-result').hidden = false;
    el('capture-time').textContent = `Captured ${el('panel').selectedOptions[0].textContent} at ${new Date().toLocaleTimeString()}`;
    el('capture-status').textContent = 'Capture ready below. This is a snapshot, not a live stream.';
  } catch { el('capture-status').textContent = 'Panel capture failed. Check the panel connection and retry. Any previous capture is unchanged.'; }
  finally { el('capture').disabled = false; }
};
loadPanels();
panelsTimer = setInterval(loadPanels, 15000);
el('logout').onclick = async () => {
  await fetch('/api/auth/logout', {method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':csrf}, body:'{}'});
  location.replace('/login');
};
