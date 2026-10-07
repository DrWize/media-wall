'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
class Element{
  constructor(){this.children=[];this.value='all';this.checked=true;}
  append(child){this.children.push(child);}
  replaceChildren(...children){this.children=children;}
}
(async()=>{
  const elements={},get=id=>elements[id]||(elements[id]=new Element());
  let status=200,rows=[{timestamp:'2026-10-06T00:00:00Z',event:'<img onerror=bad>',seconds:1.2345,display:'Panel',origin:'service'}],poll,paths=[];
  const context=vm.createContext({document:{getElementById:get,createElement:()=>new Element()},setInterval:fn=>{poll=fn;},fetch:async path=>{paths.push(path);return{status,ok:status===200,json:async()=>({records:rows})};}});
  vm.runInContext(fs.readFileSync('service/timing-admin.js','utf8'),context);
  const settle=()=>new Promise(r=>setImmediate(r));await settle();
  assert.equal(get('timing-rows').children[0].children[1].textContent,rows[0].event);
  assert.equal(get('timing-rows').children[0].children[2].textContent,'1.2345 s');
  get('timing-category').value='plant';await get('timing-category').onchange();assert.match(paths.at(-1),/category=plant/);
  get('timing-auto').checked=false;const count=paths.length;poll();assert.equal(paths.length,count);
  rows=[];await get('timing-refresh').onclick();assert.equal(get('timing-rows').children.length,0);assert.match(get('timing-status').textContent,/No timings/);
  status=500;await get('timing-refresh').onclick();assert.match(get('timing-status').textContent,/unavailable/);assert.equal(get('timing-refresh').disabled,false);
  status=401;get('timing-auto').checked=true;await get('timing-refresh').onclick();assert.equal(get('timing-auto').checked,false);
  let requests=[],fail=false;
  const telemetry=vm.createContext({location:{pathname:'/wall/test'},console:{info(){}},setInterval(){},fetch:async(path,options)=>{requests.push({path,options});if(fail)throw Error('offline');return{status:200,ok:true};}});
  vm.runInContext(fs.readFileSync('service/timing-client.js','utf8'),telemetry);
  telemetry.PerformanceLogs.record({event:'plants.browser_dom_render',seconds:0.1});
  fail=true;await telemetry.PerformanceLogs.flush();fail=false;await telemetry.PerformanceLogs.flush();
  assert.equal(requests.at(-1).path,'/api/wall/test/timings');
  assert.equal(JSON.parse(requests.at(-1).options.body).records.length,1);
  console.log('Timing UI passed: table text safety, durations, filters, auto refresh, empty/error/auth states and browser upload retry.');
})().catch(error=>{console.error(error);process.exitCode=1;});
