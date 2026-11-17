(function(root){
  'use strict';
  const escape=value=>String(value??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
  const unique=values=>[...new Set(values)];
  const randomId=prefix=>prefix+'-'+(globalThis.crypto?.randomUUID?.().replaceAll('-','')||Array.from({length:16},()=>Math.floor(Math.random()*16).toString(16)).join('')).slice(0,8);
  function draftFor(model){
    const old=model.display_draft||{},home=old.home_id||model.homes[0].id;
    const selections=old.media_selections?{video:[...old.media_selections.video],music:[...old.media_selections.music]}:{video:[],music:[]};
    if(!old.media_selections)for(const p of model.players){
      if((old.source_ids||[]).includes(p.source_id))selections[p.kind==='sonos'?'music':'video'].push(p.source_id);
    }
    return {...old,name:old.name||'',home_id:home,room_id:old.room_id||'',target:old.target||'browser',
      clock_timezone:old.clock_timezone||model.homes.find(h=>h.id===home)?.timezone||'',
      node:old.node||'',url:old.url||'',follow_room:!!old.follow_room,setup_step:old.setup_step||1,
      media_selections:selections,source_ids:unique(selections.video.concat(selections.music))};
  }
  function filteredPlayers(model,output,search=''){
    const needle=search.trim().toLowerCase(),states=new Map((output?.players||[]).map(p=>[p.entity,p]));
    return model.players.map(p=>({...p,...states.get(p.entity),room:model.rooms.find(r=>r.id===p.room_id)?.name||p.area_name||'Unassigned'}))
      .filter(p=>[p.label,p.entity,p.room,p.app,p.title,p.artist,p.device_type].join(' ').toLowerCase().includes(needle));
  }
  function groups(players){
    const result={stream:[],active:[],inactive:[]};
    for(const player of players){
      const state=player.state;
      const group=!player.tv_audio&&['playing','paused','buffering'].includes(state)?'stream':
        !state||['off','unavailable','unknown'].includes(state)?'inactive':'active';
      result[group].push(player);
    }
    return result;
  }
  function addPlayer(draft,player){
    if(!player.enabled)return;
    const id=player.source_id,slot=player.kind==='sonos'?'music':'video';
    if(!draft.source_ids.includes(id))draft.media_selections[slot]=unique([...draft.media_selections[slot],id]);
    draft.source_ids=unique(draft.media_selections.video.concat(draft.media_selections.music));
    draft.follow_room=false;
  }
  function removePlayer(draft,id){
    for(const slot of ['video','music'])draft.media_selections[slot]=draft.media_selections[slot].filter(value=>value!==id);
    draft.source_ids=unique(draft.media_selections.video.concat(draft.media_selections.music));
    draft.follow_room=false;
  }
  function validateStep(draft){
    if(draft.setup_step===1&&!draft.name.trim())throw Error('Name your screen to continue.');
    if(draft.setup_step===2&&!draft.room_id)throw Error('Choose a room for this screen.');
    if(draft.setup_step===3&&!draft.source_ids.length)throw Error('Add at least one player.');
  }
  function mount(container,options){
    const model=options.model(),draft=draftFor(model),$=id=>container.querySelector('#'+id);
    model.display_draft=draft;
    const opts=(values,selected)=>values.map(v=>`<option value="${escape(v.id)}"${v.id===selected?' selected':''}>${escape(v.name)}</option>`).join('');
    const context=()=>[model.homes.find(h=>h.id===draft.home_id)?.name,model.rooms.find(r=>r.id===draft.room_id)?.name].filter(Boolean).join(' / ');
    const label=id=>model.players.find(p=>p.source_id===id)?.label||id;
    let extras=null;
    let alive=true,pickerMode=null,output=null,search='',scanNumber=0,scanMessage='',showGuide=!draft.source_ids.length,notice='';
    function collect(){
      for(const [id,key] of [['screen-name','name'],['screen-home','home_id'],['screen-room','room_id'],['screen-target','target'],['screen-zone','clock_timezone'],['screen-node','node'],['screen-url','url']])if($(id))draft[key]=$(id).value;
      if($('screen-follow'))draft.follow_room=$('screen-follow').checked;
      if(extras)Object.assign(draft,extras.collect());
      return {display_draft:structuredClone(draft),rooms:structuredClone(model.rooms)};
    }
    function section(){
      return `<section class="media-section"><h2>Players on this screen</h2>${draft.source_ids.map(id=>`<div class="screen-player"><span>${escape(label(id))}</span><button type="button" data-remove="${escape(id)}" aria-label="Remove ${escape(label(id))}">Remove</button></div>`).join('')||'<p class="muted">No players added yet.</p>'}<p class="muted">This screen follows these players across shows, music and apps. Your selections stay saved when playback stops.</p>${draft.source_ids.length?'<button type="button" id="add-player">+ Add another player</button>':''}</section>`;
    }
    function render(){
      const step=draft.setup_step;
      let body='';
      if(step===1)body='<h1>What would you like to call this screen?</h1><label>Screen name<input id="screen-name" placeholder="Living room display" maxlength="120" value="'+escape(draft.name)+'"></label><p>You can change this later.</p>';
      if(step===2)body=`<h1>Where will this screen be?</h1><label>Home<select id="screen-home">${opts(model.homes,draft.home_id)}</select></label><label>Room<select id="screen-room"><option value="">Choose a room</option>${opts(model.rooms.filter(r=>r.home_id===draft.home_id),draft.room_id)}</select></label><button type="button" id="create-room">+ Create room</button><div id="new-room" hidden><label>Room name<input id="new-room-name" maxlength="120"></label><div class="row"><button type="button" id="save-room">Save room</button><button type="button" id="cancel-room">Cancel</button></div></div>`;
      if(step===3)body=`<h1>Choose the players this screen should show.</h1>${section()}<p role="status">${escape(notice)}</p><section id="player-guide" class="card" ${showGuide?'':'hidden'}><h2>Add a player</h2><p>Play something the way you normally would. Start your favourite show or some music using your usual app and device. Leave it playing, then check Home Assistant.</p><div class="row"><button type="button" id="check-playback" class="primary">Check what is playing</button><button type="button" id="choose-player">Choose a player manually</button></div></section><div id="media-picker" hidden></div>`;
      if(step===4)body=`<h1>Preview and create</h1><p>Players: ${escape(draft.source_ids.map(label).join(', ')||'None')}</p><label>Open this screen on<select id="screen-target">${opts([{id:'browser',name:'Browser / tablet'},{id:'ha',name:'Home Assistant dashboard'},{id:'windows',name:'Windows display'},{id:'esp32',name:'ESP32 panel'}],draft.target)}</select></label><div id="screen-panel" class="card" ${draft.target==='esp32'?'':'hidden'}><p>Use a configured openHASP panel. MQTT must be configured in Connections.</p><label>MQTT node<input id="screen-node" value="${escape(draft.node)}"></label><label>Panel address<input id="screen-url" type="url" placeholder="http://panel.local" value="${escape(draft.url)}"></label></div>${model.editing_display_id?'<div id="editing-screen-extras"></div>':''}<h2>Preview</h2><div id="preview" class="card"><p>Refresh live preview or use sample media to check the layout.</p></div><div class="row"><button type="button" id="live-preview">Refresh live preview</button><button type="button" id="sample-preview">Use sample media</button></div><details class="optional"><summary>Screen settings</summary><label>Clock timezone<input id="screen-zone" value="${escape(draft.clock_timezone)}"></label><label><input id="screen-follow" type="checkbox" ${draft.follow_room?'checked':''}>Automatically include future players in this room</label><p class="muted">Only selected players appear on this screen unless you opt in to following this room. Existing TV/speaker associations stay in use.</p></details>`;
      container.innerHTML=`<div class="screen-progress" aria-label="Screen setup progress">Name <span>→</span> Room <span>→</span> Media <span>→</span> Preview</div>${step===1?'':`<p class="screen-context">${escape(draft.name)}${context()?' · '+escape(context()):''}</p>`}${body}<p><button type="button" id="cancel-screen" class="quiet">Cancel ${model.editing_display_id?'editing':'screen'}</button></p>`;
      $('cancel-screen').onclick=options.cancel;
      extras?.destroy();extras=null;
      if(step===4&&model.editing_display_id&&root.MediaWallScreenExtras)extras=root.MediaWallScreenExtras.mount($('editing-screen-extras'),{display:draft,api:options.api,changed:patch=>{Object.assign(draft,patch);options.changed();}});
      container.querySelectorAll('input,select').forEach(input=>input.addEventListener('input',()=>{collect();options.changed();}));
      if(step===2){
        $('screen-home').onchange=()=>{collect();draft.room_id='';draft.clock_timezone=model.homes.find(h=>h.id===draft.home_id).timezone;render();options.changed();};
        $('create-room').onclick=()=>{$('new-room').hidden=false;$('new-room-name').focus();};
        $('cancel-room').onclick=()=>{$('new-room').hidden=true;};
        $('save-room').onclick=()=>{collect();const name=$('new-room-name').value.trim();if(!name){options.error(Error('Name your room to continue.'));return;}
          let room=model.rooms.find(r=>r.home_id===draft.home_id&&r.name.toLowerCase()===name.toLowerCase());
          if(!room){room={id:randomId('room'),home_id:draft.home_id,name};model.rooms.push(room);}draft.room_id=room.id;render();options.changed();};
      }
      if(step===3){
        container.querySelectorAll('[data-remove]').forEach(b=>b.onclick=()=>{closePicker();removePlayer(draft,b.dataset.remove);notice='Player removed from this screen.';showGuide=!draft.source_ids.length;render();options.changed();});
        if($('add-player'))$('add-player').onclick=()=>{closePicker();showGuide=true;notice='';render();$('check-playback').focus();};
        $('check-playback').onclick=()=>openPicker('guided');
        $('choose-player').onclick=()=>openPicker('manual');
      }
      if(step===4){
        $('screen-target').onchange=()=>{collect();$('screen-panel').hidden=draft.target!=='esp32';options.changed();};
        $('screen-follow').onchange=()=>{collect();if(draft.follow_room){draft.media_selections={video:[],music:[]};draft.source_ids=[];for(const p of model.players.filter(p=>p.enabled&&p.home_id===draft.home_id&&p.room_id===draft.room_id))addPlayer(draft,p);draft.follow_room=true;}options.changed();};
        $('live-preview').onclick=()=>options.preview('live');$('sample-preview').onclick=()=>options.preview('simulation');
      }
    }
    async function scan(){
      const request=++scanNumber;
      output=null;scanMessage='Checking Home Assistant playback…';paintPicker();
      try{const result=await options.api('/api/onboarding/playback',{});if(!alive||request!==scanNumber)return;output=result;scanMessage='';paintPicker();}
      catch(error){if(alive&&request===scanNumber){scanMessage='Playback check failed: '+error.message;paintPicker();}}
    }
    function closePicker(){pickerMode=null;scanNumber++;output=null;scanMessage='';search='';}
    function openPicker(mode){pickerMode=mode;search='';if(mode==='guided')scan();else paintPicker();}
    function paintPicker(){
      if(!alive||!$('media-picker')||!pickerMode)return;
      const host=$('media-picker');host.hidden=false;
      const focused=container.ownerDocument.activeElement===$('playback-search'),cursor=$('playback-search')?.selectionStart;
      const matches=filteredPlayers(model,output,search),items=groups(matches),guided=pickerMode==='guided';
      const actions=p=>{
        const added=draft.source_ids.includes(p.source_id);
        return `<button type="button" data-pick="${escape(p.source_id)}" ${added||!p.enabled?'disabled':''}>${added?'Added':guided?'Yes, add this player':'Add this player'}</button>`;
      };
      const row=p=>`<article class="playback-player"><div class="playback-image">${p.has_artwork&&output?`<img alt="Media artwork" src="/api/onboarding/playback/artwork?entity=${encodeURIComponent(p.entity)}&checked=${encodeURIComponent(output.checked_at)}">`:'<span aria-hidden="true">♫</span>'}</div><div class="playback-detail"><h3>${escape(p.label)}</h3><p class="muted">${escape(p.room)} · ${escape(p.state?({playing:'Playing',paused:'Paused',buffering:'Buffering',idle:'Idle',on:'On',off:'Off',standby:'Standby',unavailable:'Unavailable',unknown:'Unknown'}[p.state]||p.state):'Not checked')}${p.app?' · '+escape(p.app):''}</p>${p.tv_audio?'<p>TV sound — no separate poster.</p>':p.title?`<p>${escape(p.title)}${p.artist?' — '+escape(p.artist):''}</p>`:''}<div class="row">${actions(p)}</div>${!p.enabled?'<p class="muted">Excluded from Media Wall. Include it in Connections first.</p>':''}<details class="device-detail"><summary>Device details</summary><p class="muted">${escape(p.entity)}<br>Type: ${escape(p.device_type||p.kind)}</p></details></div></article>`;
      const group=(name,rows)=>rows.length?`<section aria-label="${escape(name)}"><h3>${escape(name)} (${rows.length})</h3>${rows.map(row).join('')}</section>`:'';
      const count=groups(filteredPlayers(model,output)).stream.length;
      const status=scanMessage||(output?`Checked ${new Date(output.checked_at).toLocaleTimeString()} · ${count} players with media`:'Playback has not been checked. You can still choose a player.');
      const results=guided?(output?group('Players with media · all rooms',items.stream):''):output?
        group('Players with media · all rooms',items.stream)+group('Other available players',items.active)+group('Offline or unavailable players',items.inactive):group('All discovered players',matches);
      host.innerHTML=`<section class="card playback-picker" role="region" aria-label="Find media players"><h2>${guided?'Is this the player you want to add?':'Choose a player manually'}</h2><p>${guided?'Confirm the player reporting your show or music.':'Choose any discovered player, including players that are idle or unavailable.'} This adds the player, so your screen follows its playback when you change shows, music or apps.</p><label>Search by name, room, app or title<input id="playback-search" value="${escape(search)}"></label><button type="button" id="refresh-playback">Check again</button><p role="status">${escape(status)}</p>${guided&&output&&!count?'<p>Nothing is playing right now. Start playback and check again, or choose a player manually.</p>':''}<div id="playback-results">${results}${(!guided||output)&&!(guided?items.stream:matches).length&&(count||!guided)?'<p>No matching players found.</p>':''}</div><div class="row">${guided?'<button type="button" id="show-players">Show other players</button>':''}<button type="button" id="picker-done">Done</button></div></section>`;
      $('playback-search').oninput=event=>{const pos=event.target.selectionStart;search=event.target.value;paintPicker();$('playback-search').focus();$('playback-search').setSelectionRange(pos,pos);};
      $('refresh-playback').onclick=scan;
      if($('show-players'))$('show-players').onclick=()=>openPicker('manual');
      $('picker-done').onclick=()=>{closePicker();host.hidden=true;};
      host.querySelectorAll('[data-pick]').forEach(b=>b.onclick=()=>{
        const player=model.players.find(p=>p.source_id===b.dataset.pick);
        if(!player?.enabled||draft.source_ids.includes(player.source_id))return;
        addPlayer(draft,player);closePicker();showGuide=false;notice=player.label+' added to this screen.';
        render();options.changed();$('add-player').focus();
      });
      host.querySelectorAll('img').forEach(img=>img.onerror=()=>{img.hidden=true;});
      if(focused){$('playback-search').focus();$('playback-search').setSelectionRange(cursor,cursor);}
    }
    render();
    return {collect,step:()=>draft.setup_step,move:direction=>{
      collect();if(direction>0)validateStep(draft);
      draft.setup_step=Math.max(1,Math.min(4,draft.setup_step+direction));model.display_draft=draft;render();
    },destroy:()=>{alive=false;scanNumber++;extras?.destroy();}};
  }
  const api={randomId,draftFor,filteredPlayers,groups,addPlayer,removePlayer,validateStep,mount};
  if(typeof module!=='undefined')module.exports=api;else root.MediaWallScreenSetup=api;
})(typeof window==='undefined'?globalThis:window);
