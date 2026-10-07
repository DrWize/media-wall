'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
class Element {
 constructor(){this.value='';this.children=[];this.hidden=false;this.style={};this.clientWidth=480;this.clientHeight=800;this.classList={toggle(){}};}
 getAttribute(name){return this[name]||null;}
 setAttribute(name,value){this[name]=value;}
 replaceChildren(...children){this.children=children;}
}
(async()=>{
 const html=fs.readFileSync('service/preview.html','utf8');
 const elements=Object.fromEntries([...html.matchAll(/id="([^"]+)"/g)].map(m=>[m[1],new Element()]));
 elements.content.value='live';elements.mode.value='browser';elements.view.value='fit';
 const stage=new Element(),timers=new Map();let sequence=0,fail=false,version='first',calls=0;
 const context=vm.createContext({document:{getElementById:id=>elements[id],querySelector:()=>stage},
 localStorage:{getItem:()=>null},location:{replace(){}},Option:function(text,value){this.textContent=text;this.value=value;},
 ResizeObserver:class{observe(){}},URL,URLSearchParams,console,
 setTimeout:(fn,delay)=>{const id=++sequence;timers.set(id,{fn,delay});return id;},clearTimeout:id=>timers.delete(id),
 setInterval:()=>++sequence,
 fetch:async path=>{
  let data={authenticated:true,csrf:'test'};
  if(path.startsWith('/api/preview')){calls++;if(fail)throw Error('temporary');data={menu_timeout_seconds:7,source_rotation_seconds:23,kind:'live',stale:true,sources:[{id:'htpc',title:'Movie',state:'paused',artwork_version:version}],selected:{id:'htpc',title:'Movie',state:'paused',artwork_version:version}};}
  if(path==='/api/panels')data=[{id:'0',name:'Living room'}];
  return{ok:true,status:200,json:async()=>data};
 }});
 vm.runInContext('globalThis.MediaWallMenuSpec='+fs.readFileSync('service/display_menu.json','utf8')+';'+fs.readFileSync('service/display-menu.js','utf8'),context);
 vm.runInContext(fs.readFileSync('service/preview.js','utf8'),context);
 await new Promise(resolve=>setImmediate(resolve));
 assert.match(elements.image.src,/version=first/);
 assert.match(elements.status.textContent,/Paused.*Data stale/);
 elements.image.onload();assert.match(elements.status.textContent,/Paused.*Data stale/);
 // Auto off keeps a separate three-second data/recovery poll.
 assert.equal(elements.overlay.hidden,true);
 elements.auto.onclick();assert.equal(vm.runInContext('auto',context),false);
 assert.ok([...timers.values()].some(timer=>timer.delay===3000));
 assert.equal(timers.get(vm.runInContext('hideTimer',context)).delay,7000);timers.get(vm.runInContext('hideTimer',context)).fn();version='second';
 await vm.runInContext('update(false,false)',context);
 assert.match(elements.image.src,/version=second/);assert.equal(elements.overlay.hidden,true);
 elements.image.onerror();await vm.runInContext('update(false,false)',context);
 assert.match(elements.image.src,/retry=1/);assert.equal(elements.overlay.hidden,true);
 fail=true;await vm.runInContext('update(false,false)',context);
 assert.match(elements.status.textContent,/Retrying automatically/);
 fail=false;await vm.runInContext('update(false,false)',context);
 assert.ok(calls>=5);assert.ok([...timers.values()].some(timer=>timer.delay===3000));
 // Background polling must not postpone source rotation indefinitely.
 elements.auto.onclick();const rotation=vm.runInContext('rotationTimer',context);
 await vm.runInContext('update(false,false)',context);
 assert.equal(vm.runInContext('rotationTimer',context),rotation);
 console.log('Preview API recovery checks passed: polling with Auto off, artwork versions/retries, hidden menu, temporary failure recovery and independent rotation.');
})().catch(error=>{console.error(error);process.exitCode=1;});
