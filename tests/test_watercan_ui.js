'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
class Element{
  constructor(){this.children=[];this.dataset={};this.style={};this.hidden=false;this.attributes={};this.srcWrites=0;}
  append(...items){for(const item of items){item.remove();item.parent=this;this.children.push(item);}}
  remove(){if(this.parent){this.parent.children=this.parent.children.filter(x=>x!==this);this.parent=null;}}
  setAttribute(k,v){this.attributes[k]=v;}
  set src(value){this.source=value;this.srcWrites++;}get src(){return this.source;}
}
(async()=>{
  let now=0,modules=['media','watercan'],code=200,failPlants=false,poll,hide;
  const elements={},requests=[];
  const get=id=>elements[id]||(elements[id]=new Element());
  let plants=Array.from({length:25},(_,i)=>({entity_id:'plant.plant_'+(i+1),number:i+1,name:'Pilea peperomioides',severity:i===4?'warning':'ok',messages:i===4?['Low moisture','High temperature']:['OK'],thumbnail_version:'same'}));
  const context=vm.createContext({document:{getElementById:get,createElement:()=>new Element(),fullscreenEnabled:false},location:{pathname:'/wall/ipad'},URLSearchParams,Date:class extends Date{static now(){return now;}},clearInterval(){},setInterval:fn=>{poll=fn;},setTimeout:fn=>{hide=fn;return 1;},clearTimeout(){},fetch:async url=>{
    requests.push(url);const isPlants=url.endsWith('/watercan');
    return {status:code,ok:code===200&&(!isPlants||!failPlants),json:async()=>isPlants?{plants,connecting:false,stale:false,last_success:1}:{display:'iPad',modules,stale:false,selected:null}};
  }});
  vm.runInContext(fs.readFileSync('service/watercan.js','utf8'),context);
 vm.runInContext('globalThis.MediaWallMenuSpec='+fs.readFileSync('service/display_menu.json','utf8')+';'+fs.readFileSync('service/display-menu.js','utf8'),context);
  vm.runInContext(fs.readFileSync('service/renderer.js','utf8')+fs.readFileSync('service/wall.js','utf8'),context);
  const settle=()=>new Promise(r=>setImmediate(r));await settle();
  assert.equal(get('overlay').hidden,true);
  get('artwork').onclick();assert.equal(get('overlay').hidden,false);
  hide();assert.equal(get('overlay').hidden,true);
  now=3000;poll();await settle();assert.equal(get('overlay').hidden,true);
  get('artwork').onclick();get('module-watercan').onclick();await settle();
  assert.equal(get('overlay').hidden,false);assert.equal(get('next').hidden,true);assert.equal(get('auto').hidden,true);hide();assert.equal(get('overlay').hidden,true);
  get('watercan-view').onclick();assert.equal(get('overlay').hidden,false);
  assert.equal(get('overlay').hidden,false);assert.equal(get('media-details').hidden,true);
  assert.equal(get('watercan-view').hidden,false);assert.equal(get('watercan-plants').children.length,25);
  const row=get('watercan-plants').children[4],image=row.children[0];
  assert.equal(row.children[1].textContent,'5');assert.equal(row.children[2].textContent,'Pilea peperomioides');
  assert.equal(row.children[3].textContent,'Low moisture');assert.equal(row.children[3].className,'plant-status warning');
  assert.match(image.src,/plant-thumbnail\?entity=plant.plant_5/);
  const initialWrites=image.srcWrites;now=6000;poll();await settle();
  assert.equal(row.children[3].textContent,'High temperature');assert.equal(image.srcWrites,initialWrites);
  failPlants=true;now=9000;poll();await settle();assert.match(get('watercan-status').textContent,/last known/);assert.equal(get('watercan-plants').children.length,25);
  failPlants=false;plants=plants.slice(0,1);now=12000;poll();await settle();assert.equal(get('watercan-plants').children.length,1);
  modules=['media'];now=15000;poll();await settle();assert.equal(get('watercan-view').hidden,true);assert.equal(get('artwork').hidden,false);assert.equal(get('module-watercan').hidden,true);
  modules=['media','watercan'];now=18000;poll();await settle();get('module-watercan').onclick();await settle();
  code=403;now=21000;poll();await settle();assert.equal(get('watercan-view').hidden,true);assert.equal(get('module-watercan').hidden,true);assert.match(get('idle').textContent,/link again/);
  const count=requests.length;now=24000;poll();await settle();assert.equal(requests.length,count);
  assert.ok(requests.every(url=>url.startsWith('/api/wall/ipad/')));
  console.log('Watercan UI passed: 25 rows, native text semantics, warning cycling, photo reuse, outage retention, dynamic removal, disable and revoked access.');
})().catch(error=>{console.error(error);process.exitCode=1;});
