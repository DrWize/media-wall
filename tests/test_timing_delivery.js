'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const settle=()=>new Promise(resolve=>setImmediate(resolve));
function client(respond,pathname='/wall/test'){
  const requests=[],timers=new Map();let serial=0;
  const context=vm.createContext({location:{pathname},AbortController,console:{info(){}},
    performance:{now:()=>1000},setInterval(){},
    setTimeout:(fn,delay)=>{const id=++serial;timers.set(id,{fn,delay});return id;},clearTimeout:id=>timers.delete(id),
    fetch:async(path,options)=>{const request={path,data:options?.body?JSON.parse(options.body):null,options};requests.push(request);return respond(request,requests.length);}});
  vm.runInContext(fs.readFileSync('service/timing-client.js','utf8'),context);
  async function fire(delay){await settle();const timer=[...timers].find(([,item])=>item.delay===delay);assert.ok(timer,`Expected ${delay} ms timer`);timers.delete(timer[0]);timer[1].fn();await settle();}
  return{api:context.PerformanceLogs,pages:context.PageTimings,requests,timers,fire};
}
const ok=()=>({ok:true,status:200,json:async()=>({accepted:true})});
const watchdog=setTimeout(()=>{console.error('Timing delivery test did not complete');process.exit(1);},5000);
(async()=>{
  const report={action:'finish',operation_id:'a'.repeat(32),client_id:'b'.repeat(32),outcome:'ready',seconds:1.25};
  const retry=client((request,n)=>{if(n===1)throw Error('connection lost');return ok();});
  const delivery=retry.api.operation(report);
  // Attach handlers before advancing timers so the pre-fix failure is reported cleanly.
  let failure;delivery.catch(error=>{failure=error;});
  await retry.fire(250);await delivery;
  assert.equal(failure,undefined);assert.equal(retry.requests.length,2);
  assert.deepEqual(retry.requests[0].data,retry.requests[1].data);
  assert.equal(retry.timers.size,0);

  // The server may have stored a completion before its response is lost.
  const lost=client((request,n)=>({ok:true,status:200,json:async()=>{if(n===1)throw Error('response lost');return{accepted:false};}}));
  const replay=lost.api.operation(report);await lost.fire(250);
  assert.equal((await replay).accepted,false);assert.equal(lost.requests.length,2);
  assert.deepEqual(lost.requests[0].data,lost.requests[1].data);

  const ordered=client((request,n)=>n===1?{ok:false,status:503}:ok());
  const run=ordered.pages.begin('page');ordered.pages.cancel(run);
  await settle();assert.deepEqual(ordered.requests.map(r=>r.data.action),['page_start']);
  await ordered.fire(250);
  assert.deepEqual(ordered.requests.map(r=>r.data.action),['page_start','page_start','finish']);
  assert.equal(ordered.requests.at(-1).data.outcome,'cancelled');
  assert.equal(new Set(ordered.requests.map(r=>r.data.operation_id)).size,1);

  const offline=client(()=>{throw Error('offline');});
  const exhausted=offline.api.operation(report).catch(error=>error);
  await offline.fire(250);await offline.fire(1000);
  assert.match((await exhausted).message,/offline/);assert.equal(offline.requests.length,3);assert.equal(offline.timers.size,0);

  for(const status of [400,401,403]){
    const denied=client(()=>({ok:false,status}));
    await denied.api.operation(report).catch(()=>{});
    assert.equal(denied.requests.length,1);assert.equal(denied.timers.size,0);
    if(status!==400){await denied.api.operation(report);assert.equal(denied.requests.length,1);}
  }

  const hung=client((request,n)=>n===1?new Promise((resolve,reject)=>request.options.signal.addEventListener('abort',()=>reject(Error('aborted')))):ok());
  const recovered=hung.api.operation(report);await hung.fire(3000);await hung.fire(250);await recovered;
  assert.equal(hung.requests.length,2);assert.equal(hung.timers.size,0);

  const admin=client((request,n)=>{
    if(n===1)return{ok:false,status:503};
    if(request.path==='/api/auth/status')return{ok:true,status:200,json:async()=>({authenticated:true,csrf:'test-csrf'})};
    return ok();
  },'/');
  const authenticated=admin.api.operation(report);await admin.fire(250);await authenticated;
  assert.equal(admin.requests.at(-1).options.headers['X-CSRF-Token'],'test-csrf');
  assert.equal(admin.requests.at(-1).path,'/api/operations');
  console.log('Timing delivery passed: transient retry, stable identity/duration, start-before-finish, bounded failure, auth rejection, request timeout and Admin auth recovery.');
})().catch(error=>{console.error(error);process.exitCode=1;}).finally(()=>clearTimeout(watchdog));
