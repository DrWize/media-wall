'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
async function session(){
  const elements=Object.fromEntries(['media-details','module-media','module-watercan','artwork','image','idle','overlay','title','subtitle','status','next','auto','fullscreen'].map(id=>[id,{hidden:true,setAttribute(){}}]));
  let now=0,poll,hide,code=200,sourceOverride;const requests=[];
  const context=vm.createContext({document:{getElementById:id=>elements[id],fullscreenEnabled:false},location:{pathname:'/wall/ipad'},URLSearchParams,
    Date:{now:()=>now},clearTimeout(){},setTimeout:fn=>{hide=fn;return 1;},setInterval:fn=>{poll=fn;},
    fetch:async url=>{requests.push(url);return {status:code,ok:code===200,json:async()=>({display:'iPad',stale:false,selected:sourceOverride===undefined?{id:url.includes('next=1')?'two':'one',title:'Film',artwork_version:'v1'}:sourceOverride})};}});
 vm.runInContext('globalThis.MediaWallMenuSpec='+fs.readFileSync('service/display_menu.json','utf8')+';'+fs.readFileSync('service/display-menu.js','utf8'),context);
  vm.runInContext(fs.readFileSync('service/wall.js','utf8'),context);
  await new Promise(resolve=>setImmediate(resolve));
  return {elements,requests,fail:()=>{code=503;},recover:()=>{code=200;},setSource:source=>{sourceOverride=source;},tick:async time=>{now=time;poll();await new Promise(resolve=>setImmediate(resolve));},hide:()=>hide(),expire:()=>{code=403;}};
}
(async()=>{
  const a=await session(),b=await session();
  assert.equal(a.elements.image.hidden,false);assert.equal(a.elements.fullscreen.hidden,true);
  a.elements.artwork.onclick();a.hide();assert.equal(a.elements.overlay.hidden,true);
  await a.tick(3000);assert.equal(a.elements.overlay.hidden,true);
  a.elements.auto.onclick();assert.equal(a.elements.auto.textContent,'Auto: off');
  await a.tick(18000);assert.match(a.requests.at(-1),/next=0/);
  await b.tick(18000);assert.match(b.requests.at(-1),/next=1/);
  a.elements.next.onclick();await new Promise(resolve=>setImmediate(resolve));assert.match(a.requests.at(-1),/next=1/);
  a.hide();a.fail();await a.tick(19000);assert.equal(a.elements.overlay.hidden,true);
  a.elements.image.onerror();assert.equal(a.elements.overlay.hidden,true);
  a.recover();await a.tick(20000);assert.equal(a.elements.overlay.hidden,true);
  a.expire();await a.tick(21000);assert.equal(a.elements.image.hidden,true);assert.match(a.elements.idle.textContent,/link again/);
  const count=a.requests.length;await a.tick(24000);assert.equal(a.requests.length,count);
  const c=await session();
  c.setSource({id:'one',title:'Film',state:'paused',artwork_version:'v1'});
  await c.tick(3000);assert.equal(c.elements.status.textContent,'Paused');assert.equal(c.elements.image.hidden,false);
  c.setSource({id:'two',title:'Other',state:'playing',artwork_version:'v2'});
  await c.tick(6000);assert.equal(c.elements.title.textContent,'Other');assert.equal(c.elements.status.textContent,'');
  c.setSource(null);
  await c.tick(9000);assert.equal(c.elements.image.hidden,true);assert.equal(c.elements.idle.hidden,false);assert.equal(c.elements.status.textContent,'');
  c.elements.artwork.onclick();c.elements.next.onclick();await new Promise(resolve=>setImmediate(resolve));
  await c.tick(30000);assert.equal(c.elements.image.hidden,true);assert.equal(c.elements.status.textContent,'');
  c.setSource({id:'one',title:'Film',state:'playing',artwork_version:'v1'});
  await c.tick(33000);assert.equal(c.elements.image.hidden,false);assert.equal(c.elements.status.textContent,'');
  console.log('Web display checks passed: polling, independent Auto/Next, menu timeout, pause expiry/fallback/resume and expired access.');
})().catch(error=>{console.error(error);process.exitCode=1;});
