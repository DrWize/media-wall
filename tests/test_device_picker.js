'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const picker=require('../service/device-picker.js');
const rooms=[{id:'living',name:'Living room',home_id:'home'},{id:'remote',name:'Remote rooms',home_id:'other'}];
const players=[
  {entity:'media_player.arc',source_id:'arc',label:'Sonos Arc',kind:'sonos',enabled:true,home_id:'home',room_id:'living'},
  {entity:'media_player.apple_tv',source_id:'tv',label:'Apple TV',kind:'apple_tv',manufacturer:'Apple',model:'Apple TV 4K',enabled:true,home_id:'home',room_id:'living'},
  ...Array.from({length:40},(_,i)=>({entity:`media_player.cast_${i}`,source_id:`cast-${i}`,label:`Remote Chromecast ${i}`,device_type:'chromecast',kind:'media',enabled:true,home_id:'other',room_id:i<20?'remote':''}))
];
const state={search:'REMOTE chromecast',type:'chromecast',room:'remote',show:'included'};
const matches=picker.filter(players,rooms,state);
assert.equal(matches.length,20);
picker.setEnabled(players,matches.map(p=>p.entity),false);
assert.equal(picker.filter(players,rooms,state).length,0);
assert.ok(players.slice(22).every(p=>p.enabled),'Hidden devices must keep their selection');
assert.ok(players.slice(0,2).every(p=>p.enabled));
assert.equal(picker.filter(players,rooms,{...state,show:'excluded'}).length,20);
assert.equal(picker.filter(players,rooms,{search:'MEDIA_PLAYER.CAST_39',show:'all'}).length,1);
assert.equal(picker.filter(players,rooms,{search:'living ROOM',show:'included'}).length,2);
assert.equal(picker.filter(players,rooms,{search:'apple 4k',show:'included'}).length,1);
assert.equal(picker.identity(players[1]),'Apple · Apple TV 4K');
assert.deepEqual([...picker.duplicateLabels([...players,{...players[1],entity:'media_player.apple_tv_bedroom'}])],['apple tv']);
assert.equal(picker.filter(players,rooms,{room:'__unassigned__',show:'all'}).length,20);
picker.setEnabled(players,picker.filter(players,rooms,{...state,show:'excluded'}).map(p=>p.entity),true);
assert.ok(players.every(p=>p.enabled));
picker.setRoom(players[0],rooms[0],false);
assert.equal(players[0].room_id,'');assert.equal(players[0].enabled,true);
picker.setRoom(players[0],rooms[1],true);
assert.equal(players[0].home_id,'other');assert.equal(players[0].room_id,'remote');
const screens=[{name:'Tablet',source_ids:['arc','tv']},{name:'TV only',source_ids:['tv']},{name:'All media',source_ids:null}];
players[1].enabled=false;
let impact=picker.affectedDisplays(players,screens,['arc','tv']);
assert.equal(impact.length,3);assert.equal(impact[0].blocked,false);assert.equal(impact[1].blocked,true);
assert.deepEqual(impact[1].players,['Apple TV']);
assert.equal(picker.affectedDisplays(players,[{name:'Unused',source_ids:['cast-0']}],['arc','tv']).length,0);
const paired=[{entity:'music',source_id:'old',legacy_source_id:'old',label:'Speaker',enabled:false},
  {entity:'video',source_id:'split',legacy_source_id:'old',label:'TV',enabled:true}];
assert.equal(picker.affectedDisplays(paired,[{name:'Legacy',source_ids:['old']}],['old'])[0].blocked,false);

// Exercise the real setup serializer with filtered devices absent from the DOM.
const elements=new Map(),location={replace(){}};
const context=vm.createContext({window:{MediaWallDevicePicker:picker},document:{getElementById:id=>{
  if(!elements.has(id))elements.set(id,{value:'',checked:false});return elements.get(id);
}},fetch:async()=>({ok:true,json:async()=>({authenticated:false})}),location,fixtureModel:{stage:1,active_tab:'connections',players}});
vm.runInContext(fs.readFileSync('service/setup.js','utf8'),context);
vm.runInContext('model=fixtureModel',context);
const collected=JSON.parse(vm.runInContext('JSON.stringify(collect())',context));
assert.match(vm.runInContext("randomId('room')",context),/^room-[0-9a-f]{8}$/,'Homes and rooms need a plain-HTTP fallback ID');
assert.equal(collected.players.length,42);
assert.equal(collected.players.find(p=>p.entity==='media_player.arc').enabled,true);
assert.equal(collected.players.find(p=>p.entity==='media_player.apple_tv').enabled,false);
assert.ok(collected.players.filter(p=>p.entity.includes('cast_')).every(p=>p.enabled));
console.log('Device picker passed: combined filters, bulk exclusion/restore, hidden selections, room membership, affected screens and setup serialization.');
