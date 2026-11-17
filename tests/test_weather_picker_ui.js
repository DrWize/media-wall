'use strict';
const assert=require('node:assert/strict'),extras=require('../service/screen-extras.js');
class Host{
 constructor(){this.nodes={};this.actions=[];}
 set innerHTML(value){this.html=value;this.nodes={};this.actions=[];
  for(const m of value.matchAll(/data-extra="([^"]+)"/g))this.nodes[m[1]]={value:'',disabled:false};
  for(const m of value.matchAll(/data-action="([^"]+)" data-feature="([^"]+)"/g))this.actions.push({dataset:{action:m[1],feature:m[2]},disabled:false});
 }
 querySelector(selector){return this.nodes[selector.match(/data-extra="([^"]+)"/)[1]];}
 querySelectorAll(selector){return selector==='[data-action]'?this.actions:Object.values(this.nodes);}
}
const tick=()=>new Promise(r=>setImmediate(r));
(async()=>{
 const saved={modules:['media','watercan'],plants_enabled:false,idle_weather_entity:'weather.saved',weather_enabled:false,weather_location_name:'Solna',weather_timezone:'Europe/Stockholm'};
 const host=new Host();let fail=false,entities={weather:[{entity:'weather.offline',label:'Offline',available:false}],plants:[]};
 const view=extras.mount(host,{display:saved,api:async()=>{if(fail)throw Error('Discovery failed');return entities;}});
 host.actions.find(a=>a.dataset.action==='configure').onclick();await tick();assert.match(host.html,/saved; not listed/);assert.match(host.html,/unavailable/);assert.equal(host.nodes.entity.value,'weather.saved');
 fail=true;host.nodes.refresh.onclick();await tick();assert.match(host.html,/Discovery failed/);assert.equal(host.nodes.entity.value,'weather.saved');assert.equal(view.collect().weather_enabled,false);
 fail=false;entities={weather:[],plants:[]};host.nodes.refresh.onclick();await tick();assert.match(host.html,/No weather entities/);assert.equal(host.nodes.entity.value,'weather.saved');
 host.nodes.entity.value='';host.nodes.save.onclick();assert.match(host.html,/Choose a Home Assistant weather entity/);assert.equal(view.collect().idle_weather_entity,'weather.saved');
 assert.deepEqual(extras.patch(saved,'weather'),{idle_weather_entity:'weather.saved',weather_enabled:false,weather_location_name:'Solna',weather_timezone:'Europe/Stockholm'});
 assert.deepEqual(extras.patch(saved,'plants'),{modules:['media','watercan'],plants_enabled:false});
 view.destroy();console.log('Weather picker: saved/unlisted selection, unavailable entities, failed/empty refresh, invalid selection and feature-scoped updates passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
