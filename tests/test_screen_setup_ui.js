'use strict';
const assert=require('node:assert/strict');
const setup=require('../service/screen-setup.js');

// Small event/DOM fixture: exercise the actual picker callbacks without a browser dependency.
class Element{
  constructor(tag='div',attrs='',doc={activeElement:null}){
    this.tag=tag;this.ownerDocument=doc;this.nodes=[];this.dataset={};this.value='';this.hidden=/\bhidden\b/.test(attrs);this.disabled=/\bdisabled\b/.test(attrs);
    for(const [,key,value] of attrs.matchAll(/([\w-]+)="([^"]*)"/g)){
      if(key.startsWith('data-'))this.dataset[key.slice(5)]=value;
      else this[key]=value;
    }
  }
  set innerHTML(html){
    this.html=html;this.nodes=[...html.matchAll(/<(button|input|select|div|section|img)\b([^>]*)>/g)].map(([,tag,attrs])=>new Element(tag,attrs,this.ownerDocument));
  }
  get innerHTML(){return this.html||'';}
  all(){return this.nodes.flatMap(n=>[n,...n.all()]);}
  querySelector(selector){return this.all().find(n=>n.id===selector.slice(1));}
  querySelectorAll(selector){
    if(selector.startsWith('[data-'))return this.all().filter(n=>selector.slice(6,-1) in n.dataset);
    return this.all().filter(n=>selector.split(',').includes(n.tag));
  }
  addEventListener(){}
  focus(){this.ownerDocument.activeElement=this;}
  setSelectionRange(start){this.selectionStart=start;}
}
const model={homes:[{id:'home',name:'Home',timezone:'Europe/Stockholm'}],rooms:[{id:'living',name:'Living room'},{id:'kitchen',name:'Kitchen'}],players:[
  {entity:'media_player.tv',source_id:'tv',label:'Apple TV',kind:'apple_tv',enabled:true,room_id:'living'},
  {entity:'media_player.arc',source_id:'arc',label:'Sonos Arc',kind:'sonos',enabled:true,room_id:'living'},
  {entity:'media_player.kitchen',source_id:'kitchen',label:'Kitchen speaker',kind:'sonos',enabled:true,room_id:'kitchen'},
  {entity:'media_player.offline',source_id:'offline',label:'Offline TV',kind:'media',enabled:true,room_id:'living'},
  {entity:'media_player.excluded',source_id:'excluded',label:'Excluded TV',kind:'media',enabled:false,room_id:'living'}],
  display_draft:{name:'Living room wall',room_id:'living',setup_step:3}};
const playback=players=>({checked_at:'2026-10-12T12:00:00Z',players});
const movie=playback([{entity:'media_player.tv',state:'playing',title:'Fixture movie',app:'Plex',has_artwork:true},{entity:'media_player.arc',state:'playing',tv_audio:true,title:'TV Audio'},{entity:'media_player.kitchen',state:'paused',title:'Other music'},{entity:'media_player.offline',state:'unavailable'}]);
const tick=()=>new Promise(resolve=>setImmediate(resolve));
(async()=>{
  const emptyRoomModel={...model,rooms:[],display_draft:{name:'Living room wall',setup_step:1}};
  const emptyRoomRoot=new Element();
  const emptyRoomSetup=setup.mount(emptyRoomRoot,{model:()=>emptyRoomModel,changed:()=>{},error:e=>{throw e;},cancel:()=>{}});
  assert.match(emptyRoomRoot.innerHTML,/What would you like to call this screen/);
  emptyRoomSetup.move(1);
  assert.equal(emptyRoomSetup.step(),2);
  assert.match(emptyRoomRoot.innerHTML,/Where will this screen be/);
  assert.match(emptyRoomRoot.innerHTML,/Create room/);
  emptyRoomSetup.destroy();

  const root=new Element(),requests=[];let reply=movie,changes=0;
  const mounted=setup.mount(root,{model:()=>model,changed:()=>changes++,error:e=>{throw e;},cancel:()=>{},api:async(path,data)=>{
    requests.push({path,data});if(reply instanceof Error)throw reply;return reply;
  }});
  const get=id=>root.querySelector('#'+id),pick=id=>get('media-picker').querySelectorAll('[data-pick]').find(n=>n.dataset.pick===id);
  assert.match(root.innerHTML,/Play something the way you normally would/);
  assert.equal(requests.length,0,'Guidance must not scan or start playback automatically');
  get('choose-player').onclick();
  assert.equal(requests.length,0,'Manual selection must work without a successful HA scan');
  assert.match(get('media-picker').innerHTML,/Not checked/);
  assert.ok(pick('offline'));assert.equal(pick('excluded').disabled,true);
  get('picker-done').onclick();get('check-playback').onclick();await tick();
  assert.match(get('media-picker').innerHTML,/Is this the player you want to add/);
  assert.match(get('media-picker').innerHTML,/Fixture movie/);
  assert.match(get('media-picker').innerHTML,/Kitchen/);
  assert.equal(get('media-picker').querySelectorAll('[data-pick]').length,2,'Each reported stream has its own confirmation');
  assert.equal(pick('arc'),undefined,'Sonos TV sound is not offered as independent media');
  assert.match(get('media-picker').innerHTML,/2 players with media/);
  assert.deepEqual(mounted.collect().display_draft.source_ids,[],'A scan never adds a player');
  get('show-players').onclick();
  assert.match(get('media-picker').innerHTML,/TV sound — no separate poster/);
  assert.equal(pick('arc').disabled,false,'TV-input speaker remains selectable for future music');
  get('check-playback').onclick();await tick();
  pick('tv').onclick();
  assert.deepEqual(mounted.collect().display_draft.source_ids,['tv']);assert.equal(changes,1);
  assert.equal(get('player-guide').hidden,true);assert.ok(get('add-player'));
  get('add-player').onclick();
  reply=playback([{entity:'media_player.tv',state:'off',title:'Old movie'},{entity:'media_player.arc',state:'playing',title:'Fixture song',app:'Spotify'}]);
  get('check-playback').onclick();await tick();
  assert.equal(pick('tv'),undefined,'Old off metadata must not be offered as streaming');
  pick('arc').onclick();
  assert.deepEqual(mounted.collect().display_draft.media_selections,{video:['tv'],music:['arc']});
  get('add-player').onclick();reply=movie;get('check-playback').onclick();await tick();
  assert.equal(pick('arc'),undefined,'Returning to TV hides the speaker without removing its selection');
  assert.deepEqual(mounted.collect().display_draft.source_ids,['tv','arc']);
  get('choose-player').onclick();
  assert.equal(pick('arc').disabled,true);pick('arc').onclick();
  assert.equal(changes,2,'An already-added player must not be added twice');
  reply=new Error('Synthetic outage');await get('refresh-playback').onclick();
  assert.match(get('media-picker').innerHTML,/Playback check failed/);
  assert.doesNotMatch(get('media-picker').innerHTML,/Fixture song|Checked 12/);
  assert.ok(pick('offline'),'Manual fallback remains available during a failed check');
  pick('offline').onclick();assert.equal(mounted.collect().display_draft.source_ids.length,3);
  get('add-player').onclick();reply=playback([]);get('check-playback').onclick();await tick();
  assert.match(get('media-picker').innerHTML,/Nothing is playing right now/);
  get('show-players').onclick();assert.ok(pick('offline'));
  assert.ok(requests.every(r=>r.path==='/api/onboarding/playback'),'Only the read-only setup scan is called');
  get('picker-done').onclick();
  let finish;reply=new Promise(resolve=>finish=resolve);
  get('check-playback').onclick();get('show-players').onclick();
  pick('kitchen').onclick();finish(movie);await tick();
  assert.equal(get('media-picker').hidden,true,'A late scan cannot reopen the picker after confirmation');
  const saved=mounted.collect().display_draft;mounted.destroy();
  const resumed=setup.mount(new Element(),{model:()=>({...model,display_draft:saved}),changed:()=>{},cancel:()=>{}});
  assert.deepEqual(resumed.collect().display_draft.source_ids,saved.source_ids);
  resumed.move(1);assert.equal(resumed.step(),4);resumed.destroy();
  console.log('Guided picker UI passed: explicit confirmation, sequential TV/music, cross-room results, manual/offline selection, exclusions, retries, stale responses and reload.');
})().catch(error=>{console.error(error);process.exitCode=1;});
