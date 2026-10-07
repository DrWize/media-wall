'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
class Image{
  constructor(src){this.src=src;this.complete=false;this.naturalWidth=0;this.listeners={};this.decode=()=>Promise.resolve();}
  addEventListener(name,fn){(this.listeners[name]??=new Set()).add(fn);}
  removeEventListener(name,fn){this.listeners[name]?.delete(fn);}
  fire(name){this.complete=true;this.naturalWidth=name==='load'?48:0;for(const fn of [...(this.listeners[name]||[])])fn();}
}
(async()=>{
  let now=0,serial=0;const requests=[],timeouts=new Map(),frames=[];
  const context=vm.createContext({location:{pathname:'/wall/test'},AbortController,performance:{now:()=>now},crypto:{randomUUID:()=>String(++serial).padStart(32,'0')},console:{info(){}},
    setInterval(){},setTimeout:(fn,delay)=>{const id=++serial;timeouts.set(id,{fn,delay});return id;},clearTimeout:id=>timeouts.delete(id),requestAnimationFrame:fn=>frames.push(fn),
    fetch:async(path,options)=>{requests.push({path,data:JSON.parse(options.body)});return{ok:true,status:200,json:async()=>({accepted:true})};}});
  vm.runInContext(fs.readFileSync('service/timing-client.js','utf8'),context);
  const settle=()=>new Promise(r=>setImmediate(r));
  const paint=async()=>{await settle();while(frames.length){frames.shift()();await settle();}};
  const run=context.PageTimings.begin('page'),one=new Image('one'),two=new Image('two');
  let decodeDone;two.decode=()=>new Promise(resolve=>decodeDone=resolve);
  const completion=context.PageTimings.ready(run,[one,two]);
  await settle();assert.equal(requests[0].data.action,'page_start');
  one.fire('load');await settle();assert.equal(requests.length,1);
  two.fire('load');await settle();assert.equal(requests.length,1);
  now=1200;decodeDone();await paint();await completion;await settle();
  assert.equal(requests.at(-1).data.action,'finish');assert.equal(requests.at(-1).data.outcome,'ready');assert.equal(requests.at(-1).data.seconds,1.2);
  assert.equal(requests.at(-1).data.cache_misses,2);assert.ok(requests.every(r=>r.path.endsWith('/operations')));
  const bad=context.PageTimings.begin('page'),broken=new Image('broken');const failed=context.PageTimings.ready(bad,[broken]);broken.fire('error');await paint();await failed;await settle();assert.equal(requests.at(-1).data.outcome,'degraded');
  const old=context.PageTimings.begin('movie','a'.repeat(32)),waiting=new Image('pending');context.PageTimings.ready(old,[waiting]);context.PageTimings.cancel(old);await settle();
  const count=requests.length;waiting.fire('load');await paint();assert.equal(requests.length,count);assert.equal(requests.at(-1).data.outcome,'cancelled');
  const timed=context.PageTimings.begin('page');timeouts.get(timed.timeout).fn();await settle();assert.equal(requests.at(-1).data.outcome,'timed_out');
  console.log('Page timings passed: waits for all images and decoding, rendering opportunity, immediate report, cache counts, degraded errors, cancellation and timeout.');
})().catch(error=>{console.error(error);process.exitCode=1;});
