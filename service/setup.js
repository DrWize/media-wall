'use strict';
const $=id=>document.getElementById(id);
let model,csrf='',busy=false,paused=false,saveTimer,saveChain=Promise.resolve(),plexTimer,selectedDisplayId;
const tabs=['base','connections','organize','displays'];
const picker=window.MediaWallDevicePicker,pickerStates={connections:{},organize:{}};
let savedExtras;
let populateRoom='',activePicker,screenSetup,previewRenderer;
const escapeText=value=>String(value??'').replace(/[&<>"']/g,ch=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[ch]));
const randomId=prefix=>prefix+'-'+(globalThis.crypto?.randomUUID?.().replaceAll('-','')||Array.from({length:16},()=>Math.floor(Math.random()*16).toString(16)).join('')).slice(0,8);
const option=(value,label,selected)=>`<option value="${escapeText(value)}"${value===selected?' selected':''}>${escapeText(label)}</option>`;
const homeOptions=selected=>model.homes.map(h=>option(h.id,h.name,selected)).join('');
const roomOptions=(home,selected)=>option('','Unassigned',selected)+model.rooms.filter(r=>r.home_id===home).map(r=>option(r.id,r.name,selected)).join('');
const playerType=p=>picker.types[picker.type(p)]||'Media player';
const playerSummary=p=>`${playerType(p)} · ${picker.roomName(p,model.rooms)} · ${p.available?'Available':'Unavailable'}`;
const displayPlayers=display=>display.source_ids==null?model.players.filter(p=>p.enabled):model.players.filter(p=>[p.source_id,p.legacy_source_id].some(id=>id&&display.source_ids.includes(id)));
const targetName=target=>({ha:'Home Assistant',windows:'Windows',esp32:'ESP32',browser:'Browser / tablet'})[target]||'Browser / tablet';
function playerChip(p){return `<span class="device-chip"><strong>${escapeText(p.label)}</strong><small>${escapeText(playerSummary(p))}</small></span>`;}
async function api(path,data){
  const response=await fetch(path,data===undefined?{}:{method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(data)});
  if(response.status===401){location.replace('/login');throw Error('Sign in to resume setup.');}
  const result=await response.json();if(!response.ok)throw Error(result.error||'Request failed. Please retry.');return result;
}
function mountApiKeys(container){
  const panel=document.createElement('details');
  panel.className='optional';
  panel.id='api-keys';
  panel.innerHTML=`<summary>API keys</summary><p>Permission: Manage channel logos</p>
    <form><label>Key name<input name="keyName" maxlength="80" required></label>
    <label>Expires in days (optional)<input name="days" type="number" min="1" max="365"></label>
    <button type="submit">Create key</button></form>
    <div hidden><p>Copy this key now. It is shown once.</p><input aria-label="New API key" readonly></div>
    <p role="status"></p><ul></ul>
    <section aria-label="SSH access">
      <h3>SSH access</h3>
      <p>Use an SSH tunnel or the configured HTTPS gateway to create a key.</p>
      <p data-ssh-unconfigured>To set up an SSH tunnel, provision the tunnel account from the Proxmox console.</p>
      <div data-ssh-configured hidden>
        <label>Tunnel command<input aria-label="SSH tunnel command" readonly></label>
        <button type="button" data-copy-ssh>Copy command</button>
        <p>Run the command in PowerShell, then <a href="http://127.0.0.1:18080/login?next=%2Fsetup%3Ftab%3Dbase%23api-keys">open Media Wall through the tunnel</a> and sign in with your Media Wall credentials.</p>
        <p data-copy-status role="status"></p>
      </div>
    </section>`;
  container.append(panel);
  const form=panel.querySelector('form'), result=panel.querySelector('div');
  const status=panel.querySelector('[role=status]'), list=panel.querySelector('ul');
  async function refresh(){
    const {keys,ssh_host:host}=await api('/api/admin/api-keys');
    const ssh=panel.querySelector('[data-ssh-configured]');
    ssh.hidden=!host;
    panel.querySelector('[data-ssh-unconfigured]').hidden=Boolean(host);
    ssh.querySelector('input').value=host
      ? 'ssh -N -L 127.0.0.1:18080:127.0.0.1:8080 mediawall-admin@'+host
      : '';
    list.replaceChildren(...keys.map(key=>{
      const row=document.createElement('li'), revoke=document.createElement('button');
      const expiry=key.expires_at===null?'No expiry':new Date(key.expires_at*1000).toLocaleString();
      row.textContent=key.name+' · '+expiry+' ';
      revoke.type='button';
      revoke.textContent='Revoke';
      revoke.onclick=()=>update(async()=>{
        await api('/api/admin/api-keys/revoke',{id:key.id});
        result.hidden=true;
        result.querySelector('input').value='';
        status.textContent='Key revoked.';
      });
      row.append(revoke);
      return row;
    }));
  }
  async function update(action){
    if(form.querySelector('button').disabled)return;
    form.querySelector('button').disabled=true;
    status.textContent='';
    try{await action();await refresh();}
    catch(error){status.textContent=error.message;}
    finally{form.querySelector('button').disabled=false;}
  }
  panel.querySelector('[data-copy-ssh]').onclick=async()=>{
    const command=panel.querySelector('[data-ssh-configured] input');
    const feedback=panel.querySelector('[data-copy-status]');
    command.select();
    try{
      if(navigator.clipboard)await navigator.clipboard.writeText(command.value);
      else if(!document.execCommand('copy'))throw Error('Clipboard unavailable');
      feedback.textContent='Command copied.';
    }catch{
      feedback.textContent='Command selected. Press Ctrl+C to copy it.';
    }
  };
  panel.addEventListener('toggle',()=>{if(panel.open)update(async()=>{});});
  if(location.hash==='#api-keys')panel.open=true;
  form.onsubmit=event=>{
    event.preventDefault();
    update(async()=>{
      const fields=new FormData(form), days=fields.get('days');
      const {token}=await api('/api/admin/api-keys/create',{
        name:fields.get('keyName'),expires_in_days:days?Number(days):null
      });
      result.querySelector('input').value=token;
      result.hidden=false;
      form.reset();
    });
  };
}
function connections(){
  const result={};
  for(const [name,fields] of Object.entries({home_assistant:['url','token'],tmdb:['token'],plex:['server_url'],mqtt:['host','port','username','password']})){
    const values={};for(const field of fields){const input=$(`${name}-${field}`);if(input&&input.value.trim()){values[field]=field==='port'?Number(input.value):input.value.trim();}}
    if(Object.keys(values).length)result[name]=values;
  }return result;
}
function collect(){
  const data={stage:model.stage};
  if(paused)return data;
  if(model.active_tab==='base'){
    data.homes=model.homes.map((h,i)=>i?{...h}:{...h,name:$('base-home').value,timezone:$('base-zone').value});
    data.base={clock_format:$('base-clock').value};
  }
  if(model.active_tab==='connections'){data.connections=connections();data.players=model.players.map(p=>({entity:p.entity,enabled:p.enabled}));}
  if(model.active_tab==='organize'){
    data.homes=model.homes.map(h=>({...h,name:$(`home-name-${h.id}`).value,timezone:$(`home-zone-${h.id}`).value}));
    data.rooms=model.rooms.map(r=>({...r,name:$(`room-name-${r.id}`).value,home_id:$(`room-home-${r.id}`).value}));
    data.players=model.players.map(p=>({entity:p.entity,enabled:p.enabled,label:p.label,kind:p.kind,home_id:p.home_id,room_id:p.room_id||''}));
    data.associations=model.associations;
  }
  if(model.active_tab==='displays'&&screenSetup)Object.assign(data,screenSetup.collect());
  return data;
}
function applyLocal(data){for(const key of ['homes','rooms','associations','display_draft'])if(data[key])model[key]=data[key];for(const p of data.players||[])Object.assign(model.players.find(old=>old.entity===p.entity),p);}
function enqueueSave(data){
  const task=saveChain.catch(()=>{}).then(()=>api('/api/onboarding',{...data,action:'save'}));saveChain=task;return task;
}
function savedMessage(){return model.editing_display_id?'Draft saved. Choose Save screen to apply.':model.adding_display?'Draft saved. Choose Create screen to apply.':model.completed?'Draft saved. Choose Save changes to apply.':'Progress saved.';}
function scheduleSave(){clearTimeout(saveTimer);saveTimer=setTimeout(()=>{const data=collect();applyLocal(data);enqueueSave(data).then(()=>{$('status').textContent=savedMessage();}).catch(showError);},600);}
function showError(error){$('status').textContent=error.message;}
async function run(operation){if(busy)return;busy=true;document.querySelectorAll('button').forEach(b=>b.disabled=true);$('status').textContent='Working…';try{await operation();}catch(error){showError(error);}finally{busy=false;document.querySelectorAll('button').forEach(b=>b.disabled=false);activePicker?.refresh();$('back').disabled=model.active_tab==='base';}}
async function saveAction(action,extra={}){
  clearTimeout(saveTimer);const data=collect();applyLocal(data);await saveChain.catch(()=>{});
  model=await api('/api/onboarding',{...data,action,...extra});render();$('status').textContent=action==='save'?savedMessage():action==='apply'?'Changes saved and applied.':'';
  if(action!=='navigate')showTabInAddress();
}
function render(){
  activePicker=null;previewRenderer?.dispose();previewRenderer=null;screenSetup?.destroy();screenSetup=null;
  const index=tabs.indexOf(model.active_tab);
  for (const link of document.querySelectorAll('[data-requires-setup]')) {
    link.hidden = !model.completed || Boolean(model.adding_display || model.editing_display_id);
  }
  for(const tab of tabs){
    const link=$(`tab-${tab}`);
    if(tab===model.active_tab)link.setAttribute('aria-current','page');
    else link.removeAttribute('aria-current');
  }
  $('content').setAttribute('aria-labelledby',`tab-${model.active_tab}`);
  $('step-label').textContent=model.completed?'System settings':`Part ${index+1} of 4`;$('back').disabled=index===0;
  const ready=model.active_tab==='displays'&&model.completed&&!model.adding_display&&!model.editing_display_id;
  $('next').textContent=model.active_tab==='displays'?(model.editing_display_id?'Save display':'Finish'):model.completed?'Save changes':'Next';$('content').setAttribute('aria-busy','false');
  $('next').hidden=ready;$('back').hidden=ready||model.completed;$('exit').hidden=ready;
  if(ready){renderReady();return;}
  if(model.active_tab==='base')renderBase();else if(model.active_tab==='connections')renderConnect();else if(model.active_tab==='organize')renderOrganize();else renderDisplay();
  if(screenSetup){$('step-label').textContent=`${model.editing_display_id?'Edit':'Add'} a screen · Step ${screenSetup.step()} of 4`;$('back').hidden=screenSetup.step()===1;$('next').textContent=screenSetup.step()===4?(model.editing_display_id?'Save screen':'Create screen'):screenSetup.step()===3?'Preview →':'Next →';}
  $('content').querySelectorAll('input,select').forEach(input=>{if(!screenSetup&&!input.closest('#password-form,.device-picker,#channel-logos,#api-keys')&&!input.matches('[data-picker-context]'))input.addEventListener('input',scheduleSave);});
}
function mountDevices(id,mode){
  activePicker=picker.mount($(id),{id,state:pickerStates[mode],players:()=>model.players,rooms:()=>model.rooms,homes:()=>model.homes,
    displays:()=>model.displays,activeSourceIds:()=>model.active_source_ids,completed:()=>model.completed,
    onEnabled:(entities,enabled)=>{applyLocal(collect());picker.setEnabled(model.players,entities,enabled);if(mode==='organize')render();scheduleSave();},
    row:p=>{
      const toggle=`<button type="button" data-enabled="${!p.enabled}">${p.enabled?'Exclude from Media Wall':'Include in Media Wall'}</button>`;
      if(mode==='connections')return `<label class="device-choice"><input id="enabled-${p.source_id}" data-enabled type="checkbox" ${p.enabled?'checked':''}>Include ${escapeText(p.label)} in Media Wall</label>`;
      if(!p.enabled)return `<div class="row"><strong>${escapeText(p.label)}</strong>${toggle}</div>`;
      const target=model.rooms.find(r=>r.id===populateRoom),member=target?`<label class="device-choice"><input type="checkbox" data-room-member ${p.room_id===target.id?'checked':''}>Include ${escapeText(p.label)} in ${escapeText(target.name)}</label>${p.room_id&&p.room_id!==target.id?`<p class="muted">Selecting moves this player from ${escapeText(picker.roomName(p,model.rooms))} to ${escapeText(target.name)}.</p>`:''}`:'';
      return `${member}<div class="organize-player"><label>Device name<input id="label-${p.source_id}" data-player-field="label" value="${escapeText(p.label)}"></label><label>Home<select id="home-${p.source_id}" data-player-field="home_id">${homeOptions(p.home_id)}</select></label><label>Room<select id="room-${p.source_id}" data-player-field="room_id">${roomOptions(p.home_id,p.room_id)}</select></label><label>Playback type<select id="kind-${p.source_id}" data-player-field="kind">${option('media','Media player',p.kind)}${option('sonos','Sonos / audio',p.kind)}${option('apple_tv','Apple TV / video',p.kind)}</select></label></div>${toggle}`;
    },
    onRowChange:(entity,input,refresh)=>{
      const p=model.players.find(p=>p.entity===entity),field=input.dataset.playerField;
      if(input.matches('[data-room-member]')){const room=model.rooms.find(r=>r.id===populateRoom);if(room)picker.setRoom(p,room,input.checked);}
      else if(field){p[field]=input.value;if(field==='home_id')p.room_id='';}else return;
      scheduleSave();if(input.tagName==='SELECT'||input.type==='checkbox')refresh();
    }});
  return activePicker;
}
function renderBase(){
  const home=model.homes[0];
  $('content').innerHTML=`<h1>Set up your base</h1><p>Your account is ready. Choose your home defaults, then connect your media.</p><div class="card"><h3>Administrator</h3><p>Signed in as <strong>${escapeText(model.base.username)}</strong>.</p><p class="muted">Media Wall address: ${escapeText(location.origin)}</p></div><h2>Home defaults</h2><label>First home name<input id="base-home" value="${escapeText(home.name)}"></label><div class="grid"><label>Home timezone<input id="base-zone" value="${escapeText(home.timezone)}" placeholder="Europe/Stockholm"></label><label>Clock format<select id="base-clock">${option('24h','24-hour',model.base.clock_format)}${option('12h','12-hour',model.base.clock_format)}</select></label></div><p class="muted">New displays use their home timezone. Each display can have a different clock timezone; weather locations stay independent.</p><details class="optional"><summary>Change administrator password</summary><form id="password-form"><label>Current password<input id="current-password" type="password" autocomplete="current-password" required></label><label>New password<input id="new-password" type="password" autocomplete="new-password" minlength="10" required></label><label>Confirm new password<input id="confirm-password" type="password" autocomplete="new-password" minlength="10" required></label><button type="submit">Change password</button><p class="muted">Changing your password signs out all sessions.</p></form></details>`;
  mountApiKeys($('content'));
  $('password-form').onsubmit=event=>{event.preventDefault();if($('new-password').value!==$('confirm-password').value){showError(Error('Passwords do not match.'));return;}const credentials={current_password:$('current-password').value,new_password:$('new-password').value};run(async()=>{await saveAction('save');await api('/api/auth/password',credentials);location.replace('/login');});};
}
function renderConnect(){
  const c=model.connections;
  $('content').innerHTML=`<h1>Connect your media</h1><p>Start with Home Assistant to find your players. You’ll arrange rooms and screens in the next steps.</p>
  <div class="card"><h3>Home Assistant</h3><div class="grid"><label>Server address<input id="home_assistant-url" type="url" placeholder="http://homeassistant.local:8123" value="${escapeText(c.home_assistant.url)}"></label><label>Access token <span class="muted">${c.home_assistant.token_configured?'Configured — leave blank to keep':'Not connected'}</span><input id="home_assistant-token" type="password" autocomplete="new-password"></label></div><p class="muted">Create a long-lived access token in your Home Assistant profile.</p><button id="discover">Connect and discover players</button><span id="discovery-status" class="muted"></span></div>
  <h2>Your devices</h2><div id="players"></div>
  <h2>Optional connections</h2>
  <details class="optional"><summary>TMDB <span>${c.tmdb.token_configured?'Connected':'Optional'}</span></summary><p class="muted">Add movie and series posters. Native artwork works without this.</p><label>API Read Access Token<input id="tmdb-token" type="password" autocomplete="new-password"></label><div class="row"><button data-test="tmdb">Test and save</button><button data-skip="tmdb">Skip</button></div></details>
  <details class="optional"><summary>Plex <span>${c.plex.token_configured?'Connected':'Optional'}</span></summary><p class="muted">Add artwork and playback details from your Plex server.</p><label>Local server address<input id="plex-server_url" type="url" value="${escapeText(c.plex.server_url)}" placeholder="http://server:32400"></label><div class="row"><button id="plex-connect">Sign in with Plex</button><button data-test="plex">Test and save</button><button data-skip="plex">Skip</button></div><p id="plex-result"></p></details>
  <details class="optional"><summary>ESP32 / MQTT <span>Only needed for ESP32 screens</span></summary><div class="grid"><label>Broker host<input id="mqtt-host" value="${escapeText(c.mqtt.host)}"></label><label>Port<input id="mqtt-port" type="number" value="${c.mqtt.port}"></label><label>Username<input id="mqtt-username" value="${escapeText(c.mqtt.username)}"></label><label>Password <span class="muted">${c.mqtt.password_configured?'Configured':''}</span><input id="mqtt-password" type="password" autocomplete="new-password"></label></div><div class="row"><button data-test="mqtt">Test and save</button><button data-skip="mqtt">Skip</button></div></details>`;
  mountDevices('players','connections');
  const logos=document.createElement('div');logos.id='channel-logos';$('content').append(logos);globalThis.ChannelLogoUI.mount(logos,api);
  $('discover').onclick=()=>run(async()=>{await saveAction('save');model=await api('/api/onboarding/discover',{connections:{}});render();$('status').textContent=model.warning||`${model.players.length} players found. Select the ones you need.`;});
  document.querySelectorAll('[data-test]').forEach(b=>b.onclick=()=>run(async()=>{await api('/api/settings/test',{target:b.dataset.test,settings:{connections:connections()}});await saveAction('save');$('status').textContent='Connection successful and saved.';}));
  document.querySelectorAll('[data-skip]').forEach(b=>b.onclick=()=>{for(const input of b.closest('details').querySelectorAll('input')){if(input.type==='password')input.value='';}b.closest('details').open=false;scheduleSave();});
  $('plex-connect').onclick=()=>run(async()=>{await saveAction('save');const pin=await api('/api/plex/signin/start',{});$('plex-result').innerHTML=`<a href="${escapeText(pin.auth_url)}" target="_blank" rel="noopener noreferrer">Open Plex sign-in</a><p class="muted">After signing in, return here. Connection status will update automatically.</p>`;clearInterval(plexTimer);plexTimer=setInterval(async()=>{try{const result=await api('/api/plex/signin/status',{id:pin.id});if(result.connected){clearInterval(plexTimer);model=await api('/api/onboarding');render();$('status').textContent='Plex connected.';}}catch(error){clearInterval(plexTimer);showError(error);}},2500);});
}
function renderOrganize(){
  const homes=model.homes.map(home=>{
    const rooms=model.rooms.filter(r=>r.home_id===home.id);
    const roomCards=rooms.map(room=>{
      const players=model.players.filter(p=>p.enabled&&p.room_id===room.id);
      const walls=model.displays.filter(d=>d.room_id===room.id);
      return `<article class="room-card"><div class="room-heading"><div><input id="room-name-${room.id}" class="room-name" aria-label="Room name" value="${escapeText(room.name)}"><select id="room-home-${room.id}" aria-label="Room home" ${model.homes.length===1?'hidden':''}>${homeOptions(room.home_id)}</select></div><div class="row"><button type="button" data-manage-room="${room.id}">Manage players</button><button type="button" data-add-wall-room="${room.id}">Add media wall</button><button type="button" class="quiet" data-remove-room="${room.id}">Remove</button></div></div><h3>Players</h3><div class="device-chips">${players.length?players.map(playerChip).join(''):'<p class="muted">No players assigned yet.</p>'}</div><h3>Media walls</h3><div class="wall-summary">${walls.length?walls.map(d=>`<span><strong>${escapeText(d.name)}</strong><small>${escapeText(targetName(d.target||(d.type==='esp32'?'esp32':'browser')))}</small></span>`).join(''):'<p class="muted">No media walls in this room.</p>'}</div></article>`;
    }).join('');
    return `<section class="home-group"><div class="home-heading"><h2>${escapeText(home.name)}</h2><span>${rooms.length} ${rooms.length===1?'room':'rooms'}</span></div>${roomCards||'<div class="card"><p>No rooms yet.</p></div>'}</section>`;
  }).join('');
  const unassigned=model.players.filter(p=>p.enabled&&!p.room_id);
  $('content').innerHTML=`<h1>Homes, rooms and devices</h1><p>Rooms describe where devices and media walls are located. A wall can still show deliberately selected players from another room.</p>${homes}<div class="row"><button id="add-room">Add room</button><button id="add-home">Add home</button></div>
  <section class="unassigned-card"><h2>Unassigned devices <span>${unassigned.length}</span></h2><p class="muted">New and legacy devices stay here until you choose a room. Media Wall never changes Home Assistant areas.</p><div class="device-chips">${unassigned.length?unassigned.map(playerChip).join(''):'<p class="muted">Every included device has a room.</p>'}</div><button type="button" id="manage-unassigned">Manage unassigned devices</button></section>
  <details class="optional home-settings"><summary>Homes and timezones</summary>${model.homes.map(h=>`<div class="home-row"><input id="home-name-${h.id}" aria-label="Home name" value="${escapeText(h.name)}"><input id="home-zone-${h.id}" aria-label="Home timezone" value="${escapeText(h.timezone)}"><button data-remove-home="${h.id}" ${model.homes.length===1?'hidden':''}>Remove</button></div>`).join('')}</details>
  <section id="player-manager" ${populateRoom||pickerStates.organize.room==='__unassigned__'?'':'hidden'}><h2>${populateRoom?`Players in ${escapeText(model.rooms.find(r=>r.id===populateRoom)?.name||'room')}`:'Unassigned devices'}</h2><p class="muted">Use clear names such as “Living room Apple TV” or “Kitchen Sonos”. Technical entity IDs remain under Device details.</p><label ${populateRoom?'':'hidden'}>Populate room<select id="populate-room" data-picker-context>${option('','Manage room assignments',populateRoom)}${model.rooms.map(r=>option(r.id,`${model.homes.find(h=>h.id===r.home_id)?.name||''} / ${r.name}`,populateRoom)).join('')}</select></label><div id="room-players"></div></section>
  <h2>TV audio associations</h2><p class="muted">Confirm a TV and speaker that belong to the same setup. This prevents duplicate TV-input audio; it does not change sound routing.</p>
  ${model.associations.map((a,i)=>model.players.some(p=>p.entity===a.tv&&p.enabled)&&model.players.some(p=>p.entity===a.speaker&&p.enabled)?`<div class="row card">${escapeText(model.players.find(p=>p.entity===a.tv)?.label)} → ${escapeText(model.players.find(p=>p.entity===a.speaker)?.label)}<button data-remove-association="${i}">Remove</button></div>`:'').join('')}
  <div class="grid"><label>TV / video player<select id="association-tv">${model.players.filter(p=>p.enabled).map(p=>option(p.entity,p.label,'')).join('')}</select></label><label>Speaker<select id="association-speaker">${model.players.filter(p=>p.enabled).map(p=>option(p.entity,p.label,'')).join('')}</select></label></div><button id="add-association">Confirm TV and speaker</button>`;
  let roomPicker=mountDevices('room-players','organize');
  if($('populate-room'))$('populate-room').onchange=()=>{populateRoom=$('populate-room').value;roomPicker.refresh();};
  const edit=operation=>{applyLocal(collect());operation();render();scheduleSave();};
  $('add-home').onclick=()=>edit(()=>model.homes.push({id:randomId('home'),name:'New home',timezone:model.homes[0].timezone}));
  $('add-room').onclick=()=>{
    const id=randomId('room');
    edit(()=>{model.rooms.push({id,name:'New room',home_id:model.homes[0].id});populateRoom=id;pickerStates.organize.room='';});
    $(`room-name-${id}`).focus();$(`room-name-${id}`).select();
    $('status').textContent='New room added. Name it, then choose its players below.';
  };
  document.querySelectorAll('[data-remove-room]').forEach(b=>b.onclick=()=>edit(()=>{model.rooms=model.rooms.filter(r=>r.id!==b.dataset.removeRoom);for(const p of model.players)if(p.room_id===b.dataset.removeRoom)p.room_id='';}));
  document.querySelectorAll('[data-remove-home]').forEach(b=>b.onclick=()=>edit(()=>{const id=b.dataset.removeHome;model.homes=model.homes.filter(h=>h.id!==id);model.rooms=model.rooms.filter(r=>r.home_id!==id);for(const p of model.players)if(p.home_id===id){p.home_id=model.homes[0].id;p.room_id='';}}));
  document.querySelectorAll('[data-remove-association]').forEach(b=>b.onclick=()=>edit(()=>model.associations.splice(Number(b.dataset.removeAssociation),1)));
  document.querySelectorAll('[data-manage-room]').forEach(b=>b.onclick=()=>{populateRoom=b.dataset.manageRoom;pickerStates.organize.room='';render();});
  $('manage-unassigned').onclick=()=>{populateRoom='';pickerStates.organize.room='__unassigned__';pickerStates.organize.show='included';render();};
  document.querySelectorAll('[data-add-wall-room]').forEach(b=>b.onclick=()=>run(async()=>{
    const room=model.rooms.find(r=>r.id===b.dataset.addWallRoom);
    clearTimeout(saveTimer);const data=collect();applyLocal(data);await saveChain.catch(()=>{});
    model=await api('/api/onboarding',{...data,action:model.completed?'save':'next'});
    if(model.completed)model=await api('/api/onboarding',{action:'add_display',stage:model.stage});
    Object.assign(model.display_draft,{home_id:room.home_id,room_id:room.id,setup_step:1});
    model=await api('/api/onboarding',{action:'save',stage:model.stage,display_draft:model.display_draft});render();
  }));
  $('add-association').onclick=()=>{const tv=$('association-tv').value,speaker=$('association-speaker').value;if(tv===speaker){showError(Error('Choose a different TV and speaker.'));return;}edit(()=>{model.associations=model.associations.filter(a=>a.speaker!==speaker);model.associations.push({tv,speaker});});};
  for(const r of model.rooms)$(`room-home-${r.id}`).onchange=()=>edit(()=>{const home=model.rooms.find(room=>room.id===r.id).home_id;for(const p of model.players)if(p.room_id===r.id)p.home_id=home;});
}
function renderDisplay(){
  screenSetup=window.MediaWallScreenSetup.mount($('content'),{
    model:()=>model,api,changed:scheduleSave,error:showError,
    cancel:()=>run(()=>saveAction('cancel_display')),
    preview:kind=>run(async()=>{await saveAction('save');const data=await api(kind==='live'?'/api/onboarding/preview':'/api/preview?kind=simulation',kind==='live'?{}:undefined);await paintPreview(data,kind==='live'?'Live preview':'Sample preview — example media',kind);})
  });
}
async function paintPreview(data,label,kind){
  const host=$('preview');host.hidden=false;host.innerHTML=`<p class="badge">${escapeText(label)}</p><div id="preview-screen"></div>`;
  const response=await fetch('/api/onboarding/viewer-template');if(!response.ok)throw Error('Preview files unavailable. Retry.');
  const template=await response.text();if(!host.isConnected)return;
  const root=$('preview-screen').attachShadow({mode:'open'});
  root.innerHTML='<link rel="stylesheet" href="/wall.css"><link rel="stylesheet" href="/display-menu.css"><link rel="stylesheet" href="/setup-preview.css">'+template;
  const sources=data.sources||[];let selected=data.selected||sources[0]||null;
  previewRenderer=window.MediaWallRenderer.mount(root,{displayId:'setup',fullscreen:false,
    fetch:async url=>{const query=new URL(url,location.href).searchParams;if(query.get('next')==='1'&&sources.length)selected=sources[(sources.findIndex(s=>s.id===selected?.id)+1)%sources.length];return {ok:true,status:200,json:async()=>({sources,selected,display:'Setup preview',modules:['media'],stale:!!data.stale})};},
    artwork:source=>kind==='simulation'?'/api/artwork/original?kind=simulation&source='+encodeURIComponent(source.id):'/api/onboarding/artwork?source='+encodeURIComponent(source.id)
  });
  $('status').textContent='';
}
function renderReady(){
  savedExtras?.destroy();
  const display=model.displays.find(d=>d.id===selectedDisplayId)||model.displays.find(d=>d.id===model.last_display_id)||model.displays.at(-1);
  const homeGroups=model.homes.map(home=>{
    const roomGroups=[...model.rooms.filter(r=>r.home_id===home.id),{id:'',name:'Unassigned',home_id:home.id}].map(room=>{
      const displays=model.displays.filter(d=>(d.home_id||model.homes[0].id)===home.id&&(d.room_id||'')===room.id);
      if(!displays.length)return '';
      return `<section class="display-room"><h2>${escapeText(room.name)}</h2><div class="display-grid">${displays.map(d=>{
        const players=displayPlayers(d),active=d.id===display.id;
        return `<article class="display-card${active?' selected':''}" data-display-card="${escapeText(d.id)}"><div class="display-card-heading"><div><h3>${escapeText(d.name)}</h3><p>${escapeText(targetName(d.target||(d.type==='esp32'?'esp32':'browser')))}</p></div><span class="mode-badge">${d.follow_room?'Follows room':'Specific players'}</span></div><div class="device-chips compact">${players.length?players.map(playerChip).join(''):'<p class="muted">No recognizable player assignments.</p>'}</div><div class="row"><button type="button" class="primary" data-open-display="${escapeText(d.id)}">Open</button><button type="button" data-edit-display="${escapeText(d.id)}">Edit</button></div></article>`;
      }).join('')}</div></section>`;
    }).join('');
    return roomGroups?`<section class="display-home"><div class="home-heading"><h2>${escapeText(home.name)}</h2></div>${roomGroups}</section>`:'';
  }).join('');
  $('content').innerHTML=`<h1>Media walls</h1><p>Each wall is grouped by its physical room. Player chips show what that wall follows, even when a selected player belongs to another room.</p>${homeGroups}<div class="row"><button id="another">Add media wall</button><a class="button" href="/admin">Open dashboard</a></div><section class="card selected-wall"><h2>${escapeText(display.name)}</h2><div id="launch-instructions"></div><div id="saved-screen-extras"></div></section>`;
  document.querySelectorAll('[data-display-card]').forEach(card=>card.onclick=event=>{if(event.target.closest('button'))return;selectedDisplayId=card.dataset.displayCard;renderReady();});
  document.querySelectorAll('[data-edit-display]').forEach(button=>button.onclick=()=>run(async()=>{model=await api('/api/onboarding',{action:'edit_display',stage:model.stage,display_id:button.dataset.editDisplay});render();$('status').textContent='';}));
  const target=display?.target;
  $('launch-instructions').textContent=target==='ha'?'Install the Media Wall companion in Home Assistant, then paste this display’s private link into its setup. Add a Media Wall dashboard card and choose the paired display.':target==='windows'?'Use Open screen in a browser now. The Windows installer is available from the dashboard when installed on this server.':target==='esp32'?'Settings have been applied to your configured openHASP panel. Verify the physical screen; Open screen shows the browser view.':'Open this link on your tablet or browser. Bookmark the display on that device.';
  document.querySelectorAll('[data-open-display]').forEach(button=>button.onclick=()=>run(async()=>{const selected=model.displays.find(d=>d.id===button.dataset.openDisplay),result=await api(`/api/displays/${selected.id}/link`,{});selectedDisplayId=selected.id;$('launch-instructions').innerHTML=`<a href="${escapeText(result.path)}" target="_blank" rel="noopener">Open ${escapeText(selected.name)}</a><p class="muted">To use another device, copy this private display link.</p>`;$('status').textContent='Display link ready.';}));
  $('another').onclick=()=>run(async()=>{model=await api('/api/onboarding',{action:'add_display',stage:model.stage});render();$('status').textContent='';});
  savedExtras=window.MediaWallScreenExtras.mount($('saved-screen-extras'),{display,api,
    commit:async patch=>{const result=await api(`/api/displays/${display.id}/update`,patch);
      model.displays=result.displays;return result.display;}});

}
$('back').onclick=()=>run(async()=>{if(screenSetup){screenSetup.move(-1);await saveAction('save');}else await saveAction('back');});
$('next').onclick=()=>run(async()=>{if(screenSetup&&screenSetup.step()<4){screenSetup.move(1);await saveAction('save');return;}const action=model.active_tab==='displays'?'finish':model.completed?'apply':'next';await saveAction(action);if(action==='finish'){selectedDisplayId=model.last_display_id;model.display_draft={};render();}});
$('exit').onclick=()=>run(async()=>{await saveAction('save');paused=true;$('content').innerHTML='<h1>Setup saved</h1><p>You can close this tab. Sign in again to resume where you left off.</p><button id="resume">Continue setup</button>';document.querySelector('footer').hidden=true;$('resume').onclick=()=>{paused=false;document.querySelector('footer').hidden=false;render();};});
$('signout').onclick=()=>run(async()=>{clearTimeout(saveTimer);await saveAction('save');await api('/api/auth/logout',{});location.replace('/login');});
function requestedTab(){
  return new URLSearchParams(location.search).get('tab');
}
function showTabInAddress(push=false){
  if(requestedTab()===model.active_tab)return;
  history[push?'pushState':'replaceState'](null,'',$(`tab-${model.active_tab}`).href);
}
async function navigateTab(tab,push){
  if(!model||busy)return;
  await run(async()=>{
    clearInterval(plexTimer);
    if(tab!==model.active_tab)await saveAction('navigate',{tab});
    else render();
    paused=false;
    document.querySelector('footer').hidden=false;
    showTabInAddress(push);
  });
  if(!push)showTabInAddress();
}
async function initialize(){
  const auth=await api('/api/auth/status');
  if(!auth.authenticated){location.replace('/login');return;}
  csrf=auth.csrf;
  model=await api('/api/onboarding');
  const tab=requestedTab();
  if(tabs.includes(tab)&&tab!==model.active_tab){
    try{model=await api('/api/onboarding',{action:'navigate',stage:model.stage,tab});}
    catch(error){showError(error);}
  }
  render();
  showTabInAddress();
  for(const link of document.querySelectorAll('.site-nav a[href^="/setup?tab="]')){
    link.onclick=event=>{
      if(event.button!==0||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
      event.preventDefault();
      navigateTab(new URL(link.href).searchParams.get('tab'),true);
    };
  }
  window.addEventListener('popstate',()=>{
    const tab=requestedTab();
    if(tabs.includes(tab))navigateTab(tab,false);
  });
}
initialize().catch(showError);
