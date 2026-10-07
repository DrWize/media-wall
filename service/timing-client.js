'use strict';
globalThis.PerformanceLogs=(()=>{
  let pending=[],busy=false,csrf=null,stopped=false;
  const wall=location.pathname.match(/^\/wall\/([^/]+)$/);
  async function request(path,options){
    const controller=new AbortController();
    const timeout=setTimeout(()=>controller.abort(),3000);
    try{
      const response=await fetch(path,{...options,signal:controller.signal});
      if(response.status===401||response.status===403){stopped=true;pending=[];return null;}
      if(!response.ok){
        const error=Error('Timing upload failed');
        error.retryable=response.status>=500&&response.status<600;
        throw error;
      }
      return await response.json();
    }finally{clearTimeout(timeout);}
  }
  async function sendOnce(path,data){
    if(stopped)return null;
    if(!wall&&csrf===null){
      const auth=await request('/api/auth/status');
      if(!auth?.authenticated){stopped=true;pending=[];return null;}
      csrf=auth.csrf;
    }
    return request(wall?'/api/wall/'+encodeURIComponent(wall[1])+'/'+path:'/api/'+path,{
      method:'POST',headers:{'Content-Type':'application/json',...(!wall?{'X-CSRF-Token':csrf}:{})},body:JSON.stringify(data)});
  }
  async function send(path,data){
    // Operation IDs make these reports replay-safe, including a lost response.
    // Keep the original browser duration and do not retry rejected access/input.
    const delays=[250,1000];
    for(let attempt=0;;attempt++){
      try{return await sendOnce(path,data);}
      catch(error){
        if(stopped||error.retryable===false||attempt===delays.length)throw error;
        await new Promise(resolve=>setTimeout(resolve,delays[attempt]));
      }
    }
  }
  async function flush(){
    if(busy||stopped||!pending.length)return;
    busy=true;
    const records=pending.splice(0,50);
    try{
      if(!wall&&csrf===null){
        const auth=await fetch('/api/auth/status').then(r=>r.json());
        if(!auth.authenticated){stopped=true;pending=[];return;}
        csrf=auth.csrf;
      }
      const response=await fetch(wall?'/api/wall/'+encodeURIComponent(wall[1])+'/timings':'/api/timings',{
        method:'POST',headers:{'Content-Type':'application/json',...(!wall?{'X-CSRF-Token':csrf}:{})},body:JSON.stringify({records})});
      if(response.status===401||response.status===403){stopped=true;pending=[];}
      else if(!response.ok)throw Error('Timing upload failed');
    }catch{pending=[...records,...pending].slice(-100);}
    finally{busy=false;}
  }
  setInterval(flush,5000);
  function record(item){console.info('[timing]',item);if(!stopped){pending.push(item);pending=pending.slice(-100);}}
  return {record,flush,operation:data=>send('operations',data)};
})();

globalThis.PageTimings=(()=>{
  const clock=()=>globalThis.performance?.now?.()??Date.now();
  const identity=()=>globalThis.crypto?.randomUUID?.().replaceAll('-','')??Array.from({length:32},()=>Math.floor(Math.random()*16).toString(16)).join('');
  const client=identity();
  const observed=new Set();
  function observe(id){
    if(!id||observed.has(id))return;
    observed.add(id);
    if(observed.size>128)observed.delete(observed.values().next().value);
    PerformanceLogs.operation({action:'observed',operation_id:id,client_id:client}).catch(()=>observed.delete(id));
  }
  function finish(run,outcome){
    if(!run||run.done)return;
    run.done=true;clearTimeout(run.timeout);
    const seconds=(clock()-run.started)/1000;
    for(const cleanup of run.cleanups)cleanup();
    // Completion reports bypass the buffered five-second timing uploads.
    run.startReport.then(()=>PerformanceLogs.operation({action:'finish',operation_id:run.id,client_id:client,outcome,seconds,cache_hits:run.hits,cache_misses:run.misses,preparation_seconds:run.prepared===undefined?0:(run.prepared-run.started)/1000})).catch(()=>{});
  }
  function begin(kind,id=identity()){
    const run={id,kind,started:clock(),done:false,generation:0,cleanups:new Set(),seen:new Set(),hits:0,misses:0};
    run.startReport=PerformanceLogs.operation({action:kind==='page'?'page_start':'selected',operation_id:id,client_id:client}).catch(()=>null);
    run.timeout=setTimeout(()=>finish(run,'timed_out'),30000);
    return run;
  }
  async function imageReady(image,run){
    if(!image.complete){
      await new Promise(resolve=>{
        const done=()=>{image.removeEventListener('load',done);image.removeEventListener('error',done);run.cleanups.delete(done);resolve();};
        run.cleanups.add(done);
        image.addEventListener('load',done);image.addEventListener('error',done);
      });
    }
    if(!image.naturalWidth)return false;
    try{if(image.decode)await image.decode();return true;}catch{return false;}
  }
  async function ready(run,images,degraded=false){
    if(!run||run.done)return;
    const generation=++run.generation;
    if(run.prepared===undefined)run.prepared=clock();
    const sources=images.map(image=>image.src);
    for(const image of images)if(!run.seen.has(image.src)){run.seen.add(image.src);if(image.complete&&image.naturalWidth)run.hits++;else run.misses++;}
    const results=await Promise.all(images.map(image=>imageReady(image,run)));
    if(run.done)return;
    await new Promise(resolve=>globalThis.requestAnimationFrame?requestAnimationFrame(()=>requestAnimationFrame(resolve)):setTimeout(resolve,16));
    if(run.done||generation!==run.generation||images.some((image,i)=>image.src!==sources[i]))return;
    finish(run,degraded||results.some(result=>!result)?'degraded':'ready');
  }
  return {begin,ready,observe,cancel:run=>finish(run,'cancelled')};
})();
