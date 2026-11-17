(function(root){
  'use strict';
  const types={sonos:'Sonos',apple_tv:'Apple TV',chromecast:'Chromecast / Google Cast',other:'Other'};
  const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const type=p=>p.device_type||(['sonos','apple_tv'].includes(p.kind)?p.kind:'other');
  const roomName=(p,rooms)=>rooms.find(r=>r.id===p.room_id)?.name||'Unassigned';
  const identity=p=>[p.manufacturer,p.model].filter(Boolean).join(' · ');
  function duplicateLabels(players){
    const counts=new Map();
    for(const p of players){const key=String(p.label||'').trim().toLowerCase();if(key)counts.set(key,(counts.get(key)||0)+1);}
    return new Set([...counts].filter(([,count])=>count>1).map(([label])=>label));
  }
  function filter(players,rooms,state={}){
    const words=String(state.search||'').toLowerCase().trim().split(/\s+/).filter(Boolean);
    return players.filter(p=>{
      const text=[p.label,p.entity,types[type(p)],roomName(p,rooms),p.area_name,p.manufacturer,p.model].join(' ').toLowerCase();
      return words.every(word=>text.includes(word))&&(!state.type||type(p)===state.type)&&
        (!state.room||(state.room==='__unassigned__'?!p.room_id:p.room_id===state.room))&&
        (state.show==='all'||(state.show==='excluded'?!p.enabled:p.enabled));
    });
  }
  function affectedDisplays(players,displays,activeSourceIds=[]){
    const active=new Set(activeSourceIds);
    return displays.flatMap(display=>{
      const assigned=players.filter(p=>display.follow_room?
        p.home_id===display.home_id&&(p.room_id||'')===(display.room_id||''):
        [p.source_id,p.legacy_source_id].some(id=>id&&(display.source_ids?display.source_ids.includes(id):active.has(id))));
      const excluded=assigned.filter(p=>!p.enabled&&(display.follow_room||[p.source_id,p.legacy_source_id].some(id=>active.has(id))));
      return excluded.length?[{name:display.name,players:excluded.map(p=>p.label),blocked:!assigned.some(p=>p.enabled)}]:[];
    });
  }
  function setEnabled(players,entities,enabled){
    const ids=new Set(entities);for(const p of players)if(ids.has(p.entity))p.enabled=enabled;
  }
  function setRoom(player,room,selected){
    if(selected){player.home_id=room.home_id;player.room_id=room.id;}
    else if(player.room_id===room.id)player.room_id='';
  }
  function mount(container,options){
    const state=options.state||{},prefix=options.id;
    state.show??='included';state.search??='';state.type??='';state.room??='';
    const select=(id,label,values,current)=>`<label>${label}<select id="${prefix}-${id}">${values.map(([value,text])=>`<option value="${escape(value)}" ${value===current?'selected':''}>${escape(text)}</option>`).join('')}</select></label>`;
    const rooms=options.rooms();
    container.innerHTML=`<div class="device-picker"><div class="device-filters" data-device-filters>
      <label class="device-search">Search devices<input id="${prefix}-search" type="search" placeholder="Name, entity, type or room" value="${escape(state.search)}"></label>
      ${select('type','Device type',[['','All types'],...Object.entries(types)],state.type)}
      ${select('room','Filter by room',[['','All rooms'],['__unassigned__','Unassigned'],...rooms.map(r=>[r.id,`${options.homes?.().find(h=>h.id===r.home_id)?.name||''} / ${r.name}`])],state.room)}
      ${select('show','Show devices',[['included','Included'],['excluded','Excluded'],['all','All']],state.show)}</div>
      <div class="row"><p id="${prefix}-count" role="status" aria-live="polite"></p><button id="${prefix}-clear" type="button" class="quiet">Clear filters</button></div>
      <div class="row device-bulk"><button id="${prefix}-exclude" type="button"></button><button id="${prefix}-include" type="button"></button></div>
      <p class="muted">Exclusions are saved throughout Media Wall. Search and filters only change what you see.</p>
      <div id="${prefix}-rows"></div><div id="${prefix}-impact" class="card" role="status" aria-live="polite" hidden></div></div>`;
    const find=id=>container.querySelector(`#${prefix}-${id}`);
    function refresh(){
      const players=options.players(),matches=filter(players,options.rooms(),state),excluded=players.filter(p=>!p.enabled).length;
      find('count').textContent=`${matches.length} matching devices · ${excluded} excluded overall`;
      for(const [action,enabled] of [['exclude',false],['include',true]]){
        const button=find(action);button.textContent=`${enabled?'Include':'Exclude'} all ${matches.length} matching devices`;
        button.disabled=!matches.some(p=>p.enabled!==enabled);
      }
      const duplicates=duplicateLabels(players);
      find('rows').innerHTML=matches.length?matches.map(p=>`<div class="device-item" data-player-entity="${escape(p.entity)}">${options.row(p)}<p class="device-detail muted">${escape(types[type(p)])} · ${escape(roomName(p,options.rooms()))} · ${p.available?'Available':'Unavailable'}${identity(p)?`<br>${escape(identity(p))}`:''}</p>${duplicates.has(String(p.label||'').trim().toLowerCase())?'<p class="duplicate-warning">Another device has this name. Add the room or device type to make it recognizable.</p>':''}<details class="device-technical"><summary>Device details</summary><p class="muted">${escape(p.entity)}</p></details></div>`).join(''):'<p class="muted">No matching devices. Clear filters or choose All to review excluded devices.</p>';
      const impact=affectedDisplays(players,options.displays?.()||[],options.activeSourceIds?.()||[]);
      find('impact').hidden=!impact.length;
      find('impact').innerHTML=`<h3>Screens affected when you apply these exclusions</h3>${impact.map(d=>`<p>${escape(d.name)}: ${escape(d.players.join(', '))}${d.blocked?'<br><strong>Cannot apply: this screen would lose its final player. Include a player or edit the screen first.</strong>':''}</p>`).join('')}<p class="muted">${options.completed?.()?'Choose Save changes to apply.':'Review selections before finishing setup.'}</p>`;
    }
    find('search').oninput=()=>{state.search=find('search').value;refresh();};
    for(const key of ['type','room','show'])find(key).onchange=()=>{state[key]=find(key).value;refresh();};
    find('clear').onclick=()=>{Object.assign(state,{search:'',type:'',room:'',show:'included'});for(const key of ['search','type','room','show'])find(key).value=state[key];refresh();};
    for(const [action,enabled] of [['exclude',false],['include',true]])find(action).onclick=()=>{
      const matches=filter(options.players(),options.rooms(),state);options.onEnabled(matches.map(p=>p.entity),enabled);refresh();
    };
    find('rows').addEventListener('change',event=>{
      const input=event.target,entity=input.closest('[data-player-entity]')?.dataset.playerEntity;
      if(input.matches('[data-enabled]')){options.onEnabled([entity],input.type==='checkbox'?input.checked:input.dataset.enabled==='true');refresh();}
      else options.onRowChange?.(entity,input,refresh);
    });
    find('rows').addEventListener('click',event=>{
      const button=event.target.closest('button[data-enabled]');if(!button)return;
      options.onEnabled([button.closest('[data-player-entity]').dataset.playerEntity],button.dataset.enabled==='true');refresh();
    });
    find('rows').addEventListener('input',event=>{
      const input=event.target;if(input.dataset.playerField&&input.tagName==='INPUT')options.onRowChange?.(input.closest('[data-player-entity]').dataset.playerEntity,input,refresh);
    });
    refresh();return {refresh};
  }
  const api={types,type,roomName,identity,duplicateLabels,filter,affectedDisplays,setEnabled,setRoom,mount};
  if(typeof module==='object'&&module.exports)module.exports=api;else root.MediaWallDevicePicker=api;
})(typeof window==='undefined'?globalThis:window);
