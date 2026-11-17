'use strict';
// The server prefixes this script with the canonical display_menu.json spec.
globalThis.DisplayMenu = (() => {
  const spec = globalThis.MediaWallMenuSpec;
  function timings(data, previous = spec) {
    return {
      menu_timeout_seconds: Number(data.menu_timeout_seconds) || previous.menu_timeout_seconds,
      source_rotation_seconds: Number(data.source_rotation_seconds) || previous.source_rotation_seconds,
      watercan_display_seconds: Number(data.watercan_display_seconds) || previous.watercan_display_seconds,
      weather_display_seconds: Number(data.weather_display_seconds) || previous.weather_display_seconds,
      menu_interaction: data.menu_interaction || previous.menu_interaction,
      gear_visibility: data.gear_visibility || previous.gear_visibility
    };
  }
  function paint(get, view, plants, weather) {
    for (const item of spec.pages) {
      const button = get('module-' + item.key);
      if (!button) continue;
      button.textContent = item.label;
      button.hidden = item.key === 'media' ? !(plants || weather) : item.key === 'watercan' ? !plants : !weather;
      button.disabled = item.key === view;
      button.setAttribute('aria-pressed', String(item.key === view));
    }
  }
  function paintOverlay(get, visible, open, view, media, preferences) {
    open = visible && open;
    const gear = get('screen-gear'), nav = get('screen-controls');
    get('overlay').hidden = !visible && preferences.gear_visibility !== 'always';
    if (gear) {
      gear.hidden = open || (!visible && preferences.gear_visibility !== 'always');
      gear.setAttribute('aria-expanded', String(open));
    }
    if (nav) nav.hidden = !visible || !open;
    if (media) media.hidden = !visible || open || view !== 'media';
    const dismiss = get('menu-dismiss');
    if (dismiss) dismiss.hidden = !visible || !open;
  }
  function progress(media, stale=false) {
    if (stale) return 'Home Assistant unavailable — showing last known media.';
    const parts = media?.state === 'paused' ? ['Paused'] : [];
    const clock = value => {const n=Math.max(0,Math.floor(value));return Math.floor(n/60)+':'+String(n%60).padStart(2,'0');};
    if (Number.isFinite(media?.position) && Number.isFinite(media?.duration) && media.duration > 0)
      parts.push(clock(media.position)+' / '+clock(media.duration));
    return parts.join(' · ');
  }
  function pages(media, plants, weather) {
    return spec.pages.filter(item=>item.key==='media'?media:item.key==='watercan'?plants:weather).map(item=>item.key);
  }
  function neighbour(view, direction, available) {
    if(!available.length)return null;
    const index=available.indexOf(view);
    if(index<0)return direction>0?available[0]:available.at(-1);
    return available[(index+direction+available.length)%available.length];
  }
  function contentTap(canvas, {blocked, navigate, information}) {
    let start=null,cancelled=false;
    const distance=event=>Math.hypot(event.clientX-start.x,event.clientY-start.y);
    canvas?.addEventListener?.('pointerdown',event=>{
      cancelled=event.isPrimary===false||event.button!==0;
      start=cancelled?null:{id:event.pointerId,x:event.clientX,y:event.clientY};
    },true);
    canvas?.addEventListener?.('pointermove',event=>{if(start&&start.id===event.pointerId&&distance(event)>5)cancelled=true;},true);
    canvas?.addEventListener?.('pointerup',event=>{if(start&&start.id===event.pointerId){if(distance(event)>5)cancelled=true;start=null;}},true);
    canvas?.addEventListener?.('pointercancel',()=>{cancelled=true;start=null;},true);
    canvas?.addEventListener?.('scroll',()=>{cancelled=true;},true);
    return event=>{
      if(event?.detail===0){cancelled=false;start=null;}
      if(cancelled||blocked()||event?.defaultPrevented||event?.button>0)return;
      if(event?.target?.closest?.('button:not(#artwork),a,input,select,textarea,[contenteditable=true],#media-details,.metadata'))return;
      const rect=canvas?.getBoundingClientRect?.();
      if(rect&&event?.detail!==0&&Number.isFinite(event?.clientX)){
        const x=event.clientX-rect.left,edge=Math.max(48,Math.min(96,rect.width*.1));
        if(x>=0&&x<=rect.width){
          if(x<edge){navigate(-1);return;}
          if(x>=rect.width-edge){navigate(1);return;}
        }
      }
      information();
    };
  }
  return {spec, timings, paint, paintOverlay, progress, pages, neighbour, contentTap};
})();
