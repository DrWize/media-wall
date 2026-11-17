const assert=require('node:assert/strict');
const extras=require('../service/screen-extras.js');
const original={id:'one',name:'Screen',web_token:'secret',modules:['media'],clock_timezone:'Europe/Stockholm',source_ids:['player']};
let state=extras.transition(original,'plants','add');assert.equal(extras.status(state,'plants'),'Enabled');
state=extras.transition(state,'plants','disable');assert.equal(extras.status(state,'plants'),'Disabled');assert.ok(state.modules.includes('watercan'));
state=extras.transition(state,'plants','enable');state=extras.transition(state,'plants','remove');assert.equal(extras.status(state,'plants'),'Not added');
state={...state,idle_weather_entity:'weather.saved',weather_location_name:'Solna',weather_timezone:'Europe/Stockholm'};
assert.equal(extras.status(state,'weather'),'Enabled');state=extras.transition(state,'weather','disable');assert.equal(state.idle_weather_entity,'weather.saved');assert.equal(state.weather_location_name,'Solna');
state=extras.transition(state,'weather','enable');state=extras.transition(state,'weather','remove');assert.equal(state.idle_weather_entity,'');assert.equal(state.weather_location_name,'');assert.equal(state.clock_timezone,original.clock_timezone);assert.deepEqual(state.source_ids,original.source_ids);assert.equal(state.web_token,original.web_token);assert.equal(extras.patch(state).id,undefined);assert.equal(extras.patch(state).web_token,undefined);
class Host{
 constructor(){this.nodes={};this.actions=[];}
 set innerHTML(value){this.html=value;this.nodes={};this.actions=[];
  for(const m of value.matchAll(/data-extra="([^"]+)"/g))this.nodes[m[1]]={value:'',disabled:false};
  for(const m of value.matchAll(/data-action="([^"]+)" data-feature="([^"]+)"/g))this.actions.push({dataset:{action:m[1],feature:m[2]},disabled:false});
 }
 get innerHTML(){return this.html;}
 querySelector(selector){return this.nodes[selector.match(/data-extra="([^"]+)"/)[1]];}
 querySelectorAll(selector){return selector==='[data-action]'?this.actions:Object.values(this.nodes);}
}
const tick=()=>new Promise(r=>setImmediate(r));
(async()=>{
 const host=new Host(),writes=[];let fail=false,data={weather:[{entity:'weather.home',label:'Home',available:true}],plants:[{entity:'plant.one',label:'One'}]};
 let saved={...original};const mounted=extras.mount(host,{display:saved,api:async()=>{if(fail)throw Error('Connection unavailable');return data;},commit:async patch=>{writes.push(patch);saved={...saved,...patch};return saved;}});
 const action=async(feature,action)=>{host.actions.find(b=>b.dataset.feature===feature&&b.dataset.action===action).onclick();await tick();};
 await action('plants','add');assert.equal(saved.plants_enabled,true);await action('plants','disable');assert.equal(saved.plants_enabled,false);await action('plants','enable');await action('plants','remove');assert.equal(extras.status(saved,'plants'),'Not added');
 fail=true;await action('weather','add');assert.match(host.html,/Connection unavailable/);assert.equal(saved.idle_weather_entity,undefined);fail=false;
 await action('weather','add');host.nodes.entity.value='weather.home';host.nodes.place.value='Solna';host.nodes.zone.value='Europe/Stockholm';host.nodes.save.onclick();await tick();assert.equal(saved.weather_enabled,true);assert.equal(saved.weather_location_name,'Solna');
 await action('weather','disable');assert.equal(saved.weather_enabled,false);assert.equal(saved.idle_weather_entity,'weather.home');await action('weather','enable');await action('weather','remove');assert.equal(saved.weather_location_name,'');assert.equal(saved.idle_weather_entity,'');
 assert.equal(saved.id,original.id);assert.equal(saved.web_token,original.web_token);assert.deepEqual(saved.source_ids,original.source_ids);assert.ok(writes.every(p=>!('id' in p)&&!('web_token' in p)));
 data={weather:[],plants:[]};await action('plants','add');assert.match(host.html,/No plants found/);assert.equal(extras.status(saved,'plants'),'Not added');await action('weather','add');assert.match(host.html,/No weather entities found/);host.nodes.cancel.onclick();
 mounted.destroy();
 let changed;const edit=new Host(),editor=extras.mount(edit,{display:{...original,idle_weather_entity:'weather.missing',weather_location_name:'Saved',weather_enabled:false},api:async()=>data,changed:p=>changed=p});
 edit.actions.find(b=>b.dataset.action==='configure').onclick();await tick();assert.match(edit.html,/saved; not listed/);assert.equal(edit.nodes.entity.value,'weather.missing');
 edit.nodes.place.value='Edited';edit.nodes.place.oninput();assert.equal(changed.weather_location_name,'Edited');assert.equal(editor.collect().weather_enabled,false);assert.equal(writes.length,8);
 const newHost=new Host(),newEditor=extras.mount(newHost,{display:{...original,weather_enabled:false,idle_weather_entity:''},api:async()=>({weather:[{entity:'weather.new',label:'New'}],plants:[]})});newHost.actions.find(a=>a.dataset.feature==='weather'&&a.dataset.action==='add').onclick();await tick();newHost.nodes.entity.value='weather.new';newHost.nodes.entity.oninput();assert.equal(newEditor.collect().weather_enabled,true);newHost.nodes.save.onclick();await tick();assert.equal(newEditor.collect().weather_enabled,true);
 console.log('Screen extras: add/disable/enable/remove, saved missing weather, discovery failure, draft versus immediate save, identity and media preservation passed.');
})().catch(e=>{console.error(e);process.exitCode=1;});
