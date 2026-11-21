// Install with: npm install --prefix .local/browser-verification --no-audit --no-fund playwright-core
const {chromium}=require('../.local/browser-verification/node_modules/playwright-core');
const fs=require('node:fs');
const path=require('node:path');
const assert=require('node:assert/strict');
const root=path.resolve(__dirname,'..');
const output=path.join(root,'.local/browser-verification');
fs.mkdirSync(output,{recursive:true});
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.MEDIA_WALL_TEST_BROWSER || undefined,headless:true});
 try {
 for(const [width,height] of [[800,480],[480,800],[2560,720],[1920,1200]]) for(const lang of ['en','sv']) {
  const page=await browser.newPage({viewport:{width,height},reducedMotion:'reduce'});
  await page.clock.install({time:new Date('2026-11-19T10:00:00Z')});
  const errors=[];page.on('pageerror',e=>errors.push(String(e)));
  await page.route('http://fixture/**',async route=>{
   const name=new URL(route.request().url()).pathname;
   if(name==='/')return route.fulfill({contentType:'text/html',body:'<!doctype html><meta charset="utf-8"><style>body{margin:0}#frame{position:relative;width:100vw;height:100vh;container-type:size}</style><link rel="stylesheet" href="/weather.css"><div id="frame"><main id="weather-view"></main></div><script src="/weather.js"></script>'});
   const file=path.join(root,'service',name.replace('/weather-icons/','/weather_icons/'));
   await route.fulfill({contentType:name.endsWith('.css')?'text/css':name.endsWith('.js')?'text/javascript':'image/svg+xml',body:fs.readFileSync(file)});
  });
  await page.goto('http://fixture/');
  for(const uv of [3,0]) {
   await page.evaluate(async({lang,uv})=>{
    const daily=Array.from({length:5},(_,i)=>({datetime:`2026-11-${19+i}T12:00:00Z`,condition:i?'snowy':'rainy',precipitation:i?4.1:0,temperature:2,templow:-3,uv_index:i?0:uv}));
    const hourly=Array.from({length:6},(_,i)=>({datetime:`2026-11-19T${11+i}:00:00Z`,condition:'snowy',temperature:0,precipitation:0.2}));
    window.fetch=async()=>({ok:true,json:async()=>({location:'Synthetic forecast',settings:{language:lang},data:{condition:'snowy',temperature:0,humidity:80,wind_speed:2,wind_gust_speed:3,daily,hourly,snow_by_date:{'2026-11-20':{complete:true,snow_expected:true,snow_cm:2.4,mixed:true}}}})});
    window.ui ||= WeatherUI.create(document.querySelector('#weather-view'));await ui.update('/fixture',true);
   },{lang,uv});
   await page.locator('img').evaluateAll(nodes=>Promise.all(nodes.map(n=>n.decode().catch(()=>{}))));
   assert.equal(await page.locator('.weather-detail').count(),uv?6:4);
   assert.match(await page.locator('.weather-details').innerText(),/≈2.4 cm/);
   const metrics=await page.evaluate(()=>{
    const view=document.querySelector('#weather-view');
    const overlaps=[];const nodes=[...view.children];
    for(let i=0;i<nodes.length;i++)for(let j=i+1;j<nodes.length;j++){const a=nodes[i].getBoundingClientRect(),b=nodes[j].getBoundingClientRect();if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>1&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1)overlaps.push([nodes[i].className,nodes[j].className]);}
    return {scrollWidth:view.scrollWidth,clientWidth:view.clientWidth,scrollHeight:view.scrollHeight,clientHeight:view.clientHeight,overlaps,brokenImages:[...document.images].filter(n=>!n.naturalWidth).length};
   });
   console.log(JSON.stringify({width,height,lang,uv,...metrics}));
   if(width>700)assert.ok(metrics.scrollHeight<=metrics.clientHeight+1);assert.deepEqual(metrics.overlaps,[]);assert.equal(metrics.brokenImages,0);assert.ok(metrics.scrollWidth<=metrics.clientWidth+1);
   await page.screenshot({path:path.join(output,`${width}-${height}-${lang}-${uv}.png`),fullPage:true});
   if(width<=700){
    await page.locator('#weather-view').evaluate(n=>{n.scrollTop=n.scrollHeight;});
    await page.screenshot({path:path.join(output,`${width}-${height}-${lang}-${uv}-bottom.png`)});
    await page.locator('#weather-view').evaluate(n=>{n.scrollTop=0;});
   }
  }
  assert.deepEqual(errors,[]);await page.close();
 }
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
