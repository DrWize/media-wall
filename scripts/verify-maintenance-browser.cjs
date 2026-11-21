const {chromium}=require('../.local/browser-verification/node_modules/playwright-core');
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
(async()=>{
  const browser=await chromium.launch({headless:true,executablePath:process.env.MEDIA_WALL_TEST_BROWSER || undefined});
  const url=process.env.MAINTENANCE_FIXTURE_URL, output=process.env.MAINTENANCE_FIXTURE_OUTPUT;
  try {
    const page=await browser.newPage({viewport:{width:1100,height:1000}});
    const errors=[]; page.on('pageerror',error=>errors.push(String(error)));
    const setup=await page.request.post(url+'/api/auth/setup',{data:{username:'fixture-admin',password:'synthetic-test-password'}});
    assert.equal(setup.status(),200);
    await page.goto(url+'/maintenance');
    await page.waitForFunction(()=>!document.querySelector('#backup').disabled);
    const original=JSON.parse(fs.readFileSync(path.join(output,'data/settings.json'),'utf8'));
    let interruptFirst=true; const sent=[];
    await page.route('**/api/maintenance',async route=>{
      if(route.request().method()==='POST') {
        sent.push(route.request().postDataJSON());
        if(interruptFirst){interruptFirst=false;return route.abort('connectionreset');}
      }
      return route.continue();
    });
    async function perform(button,state='succeeded') {
      console.log('Starting',button,state);
      const previous=JSON.parse(fs.readFileSync(path.join(process.env.MAINTENANCE_FIXTURE_EXCHANGE || path.join(output,'exchange'),'status.json'),'utf8')).operation?.id;
      await page.locator(button).click();
      if(button==='#backup') {
        await page.locator('#retry').waitFor({state:'visible'});
        await page.locator('#retry').click();
        assert.equal(sent[0].request_id,sent[1].request_id);
      }
      let result=null, refreshed=false;
      for(let attempt=0;attempt<150;attempt++) {
        try { result=await page.request.get(url+'/api/maintenance',{timeout:2000}).then(r=>r.json()); } catch {}
        if(result?.operation?.id && result.operation.id!==previous) {
          if(result.operation.state===state) break;
          if(result.operation.state!=='running') throw new Error(JSON.stringify(result.operation));
          if(!refreshed){refreshed=true;try{await page.reload({timeout:2000});}catch{}}
        }
        await new Promise(resolve=>setTimeout(resolve,1000));
      }
      assert.equal(result?.operation?.state,state,JSON.stringify(result));
      console.log('Completed',button,state);
      await page.goto(url+'/maintenance');
      try { await page.waitForFunction(()=>!document.querySelector('#backup').disabled); }
      catch(error){console.log(await page.locator('body').innerText());console.log(errors);throw error;}
      assert.deepEqual(JSON.parse(fs.readFileSync(path.join(output,'data/settings.json'),'utf8')),original);
    }
    await perform('#backup');
    const backup=await page.locator('#restore-selection').inputValue();
    assert.ok(backup);
    await page.locator('#release').selectOption('fixture-update');
    await perform('#update');
    await page.locator('#restore-selection').selectOption(backup);
    page.once('dialog', dialog => dialog.accept());
    await perform('#restore');
    await page.locator('#release').selectOption('fixture-broken');
    await perform('#update','failed');
    assert.match(await page.locator('#result').innerText(),/recovered and checked/);
    await page.screenshot({path:path.join(output,'maintenance-desktop.png'),fullPage:true});
    await page.setViewportSize({width:390,height:844});
    assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth),false);
    await page.screenshot({path:path.join(output,'maintenance-mobile.png'),fullPage:true});
    const anonymous=await browser.newContext();
    assert.equal((await anonymous.request.get(url+'/api/maintenance')).status(),401);
    assert.equal((await page.request.post(url+'/api/maintenance',{data:{action:'backup',target:'',request_id:'f'.repeat(32)}})).status(),403);
    assert.deepEqual(errors,[]);
    console.log('PASS: real Chromium one-click actions, refresh/reconnect, preserved settings, auth/CSRF and mobile width.');
  } finally {await browser.close();}
})().catch(error=>{console.error(error);process.exit(1);});
