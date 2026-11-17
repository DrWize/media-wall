'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const ids=[...fs.readFileSync('service/wall.html','utf8').matchAll(/id="([^"]+)"/g)].map(m=>m[1]);
const intervals=new Map();let sequence=0,now=0;
const context=vm.createContext({document:{fullscreenEnabled:false,title:'Home Assistant'},URLSearchParams,
  Date:{now:()=>now},setTimeout:()=>++sequence,clearTimeout(){},
  setInterval:fn=>{const id=++sequence;intervals.set(id,fn);return id;},clearInterval:id=>intervals.delete(id)});
vm.runInContext('globalThis.MediaWallMenuSpec='+fs.readFileSync('service/display_menu.json','utf8')+';'+fs.readFileSync('service/display-menu.js','utf8')+fs.readFileSync('service/renderer.js','utf8'),context);
async function card(name){
  const elements=Object.fromEntries(ids.map(id=>[id,{hidden:true,style:{},setAttribute(){},focus(){},getBoundingClientRect:()=>({left:0,width:480})}]));
  const root={querySelector:selector=>elements[selector.slice(1)],listeners:new Set(),addEventListener(type,fn){this.listeners.add(fn);},removeEventListener(type,fn){this.listeners.delete(fn);}};
  let source={id:name,title:name,artwork_version:'v1'},failure=false,resolveImage;const requests=[];
  const renderer=context.MediaWallRenderer.mount(root,{displayId:name,fullscreen:false,
    fetch:async url=>{requests.push(url);return {ok:true,status:200,json:async()=>({display:name,selected:source,sources:[source],modules:['media']})};},
    artwork:async item=>{if(failure)throw Error('Temporary artwork failure');if(resolveImage===true)return new Promise(resolve=>resolveImage=resolve);return 'blob:'+item.id;}});
  await new Promise(setImmediate);
  return {elements,root,renderer,requests,source:value=>source=value,fail:value=>failure=value,hold(){resolveImage=true;},release(){resolveImage('blob:late');}};
}
(async()=>{
  const a=await card('a'),b=await card('b');
  assert.equal(a.elements.image.src,'blob:a');assert.equal(b.elements.image.src,'blob:b');
  a.elements.auto.onclick();now=16000;for(const poll of intervals.values())poll();await new Promise(setImmediate);
  assert.match(a.requests.at(-1),/next=0/);assert.match(b.requests.at(-1),/next=1/);
  assert.equal(context.document.title,'Home Assistant');
  a.fail(true);a.source({id:'new',title:'New',artwork_version:'v2'});for(const poll of intervals.values())poll();await new Promise(setImmediate);
  assert.equal(a.elements.image.hidden,true,'Previous source artwork hidden while new artwork fails');
  a.fail(false);for(const poll of intervals.values())poll();await new Promise(setImmediate);assert.equal(a.elements.image.src,'blob:new');
  a.hold();a.source({id:'later',title:'Later',artwork_version:'v3'});for(const poll of intervals.values())poll();await new Promise(setImmediate);
  a.renderer.dispose();a.release();await new Promise(setImmediate);
  assert.equal(a.elements.image.src,'blob:new','Closed card ignores late artwork');
  assert.equal(a.root.listeners.size,0);assert.equal(intervals.size,1);
  const count=a.requests.length;for(const poll of intervals.values())poll();await new Promise(setImmediate);assert.equal(a.requests.length,count);
  b.renderer.dispose();assert.equal(intervals.size,0);
  console.log('Shared renderer passed: independent roots/selection, artwork retry, no stale image, late-result disposal and timer cleanup.');
})().catch(error=>{console.error(error);process.exitCode=1;});
