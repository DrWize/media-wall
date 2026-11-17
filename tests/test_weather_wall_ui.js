'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
async function session(plants=false,custom={}){
 const ids=['media-details','module-media','module-watercan','module-weather','watercan-view','weather-view','artwork','image','idle','overlay','title','subtitle','status','next','auto','fullscreen'];
 const elements=Object.fromEntries(ids.map(id=>[id,{hidden:true,style:{},setAttribute(){}}]));let now=0,poll,expire,source=null,stale=false,enabled=true,forbidden=false,weatherCalls=0,expiryDelay=0;const requests=[];
 const context=vm.createContext({document:{getElementById:id=>elements[id],fullscreenEnabled:false},location:{pathname:'/wall/panel'},URLSearchParams,Date:{now:()=>now},clearTimeout(){},setTimeout:(fn,delay)=>{expire=fn;expiryDelay=delay;},clearInterval(){},setInterval:fn=>{poll=fn;},WeatherUI:{create:()=>({update:()=>weatherCalls++,paint(){}})},WatercanUI:{create:()=>({update(){},paint(){}})},fetch:async url=>{requests.push(url);return ({status:forbidden?403:200,ok:!forbidden,json:async()=>url.endsWith('/watercan')?{}:{display:'Panel',selected:source,stale,modules:plants?['media','watercan']:['media'],weather_enabled:enabled,...custom}});}});
 vm.runInContext('globalThis.MediaWallMenuSpec='+fs.readFileSync('service/display_menu.json','utf8')+';'+fs.readFileSync('service/display-menu.js','utf8'),context);
 vm.runInContext(fs.readFileSync('service/renderer.js','utf8')+fs.readFileSync('service/wall.js','utf8'),context);await new Promise(setImmediate);
 return {requests,context,expiryDelay:()=>expiryDelay,elements,weatherCalls:()=>weatherCalls,tick:async time=>{now=time;poll();await new Promise(setImmediate);},source:value=>source=value,stale:value=>stale=value,enabled:value=>enabled=value,expire:()=>expire(),forbid:()=>forbidden=true};
}
(async()=>{
 const a=await session(),b=await session();assert.equal(a.elements['weather-view'].hidden,false);assert.equal(a.elements.overlay.hidden,true);assert.equal(a.elements['module-weather'].hidden,false);assert.equal(a.elements['module-watercan'].hidden,true);
 a.elements['weather-view'].onclick();assert.equal(a.elements.overlay.hidden,false);a.expire();await a.tick(3000);assert.equal(a.elements.overlay.hidden,true);
 a.source({id:'film',title:'Film',state:'playing'});await a.tick(6000);assert.equal(a.elements['weather-view'].hidden,true);assert.equal(a.elements.artwork.hidden,false);assert.equal(a.elements.overlay.hidden,true);assert.equal(b.elements['weather-view'].hidden,false);
 a.elements['module-weather'].onclick();await a.tick(9000);assert.equal(a.elements['weather-view'].hidden,false);a.forbid();await a.tick(12000);assert.equal(a.elements['weather-view'].hidden,true);assert.equal(a.elements['module-weather'].hidden,true);
 const c=await session(true);assert.equal(c.elements['watercan-view'].hidden,false);await c.tick(29999);assert.equal(c.elements['weather-view'].hidden,true);await c.tick(30000);assert.equal(c.elements['weather-view'].hidden,false);await c.tick(60000);assert.equal(c.elements['watercan-view'].hidden,false);
 c.source({id:'film'});await c.tick(63000);c.source(null);c.stale(true);await c.tick(66000);assert.equal(c.elements['weather-view'].hidden,true);
 const plantsOnly=await session(true,{weather_enabled:false});assert.equal(plantsOnly.elements['watercan-view'].hidden,false);await plantsOnly.tick(60000);assert.equal(plantsOnly.elements['watercan-view'].hidden,false);plantsOnly.source({id:'film'});await plantsOnly.tick(63000);assert.equal(plantsOnly.elements.artwork.hidden,false);
 const custom=await session(false,{menu_timeout_seconds:7,source_rotation_seconds:23});custom.elements['weather-view'].onclick();assert.equal(custom.expiryDelay(),7000);custom.source({id:'film'});await custom.tick(23000);assert.match(custom.requests.at(-1),/next=1/);custom.expire();await custom.tick(3000);assert.equal(custom.elements.overlay.hidden,true);
 console.log('Weather wall checks passed: weather-only idle, 30s Plants rotation, automatic media return, independent viewers, 10s controls and revocation.');
})().catch(e=>{console.error(e);process.exitCode=1;});
