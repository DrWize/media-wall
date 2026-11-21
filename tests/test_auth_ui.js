'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const script=fs.readFileSync('service/auth.js','utf8');
async function load(status,postResult={}) {
 const elements={},requests=[];
 const location={search:'',origin:'http://localhost:8080',replace:value=>location.destination=value};
 const context=vm.createContext({document:{getElementById:id=>elements[id]||(elements[id]={value:'',hidden:false})},location,URL,URLSearchParams,
 fetch:async(path,options)=>{requests.push({path,options});return {ok:true,json:async()=>options?postResult:status};}});
 vm.runInContext(script,context);await new Promise(resolve=>setImmediate(resolve));
 return {elements,location,context,requests};
}
(async()=>{
 const normal=await load({authenticated:false,setup_required:false});
 const {elements,location,context}=normal;
 const link='/api/artwork/original?source=plex-htpc&kind=live&version=test';
 location.search='?next='+encodeURIComponent(link);
 assert.equal(vm.runInContext('returnPath()',context),link);
 await elements.form.onsubmit({preventDefault(){}});assert.equal(location.destination,link);
 assert.equal(elements['confirm-row'].hidden,true);
 assert.equal(elements.password.minLength,undefined);
 for(const invalid of ['https://evil.test','//evil.test','/\\evil.test','/login?next=x']) {
  location.search='?next='+encodeURIComponent(invalid);assert.equal(vm.runInContext('returnPath()',context),'/setup');
 }
 const first=await load({authenticated:false,setup_required:true});
 assert.equal(first.elements.title.textContent,'Create your account');
 assert.equal(first.elements['confirm-password'].required,true);
 assert.equal(first.elements.password.minLength,10);
 first.elements.username.value='fixture';first.elements.password.value='fixture-password';first.elements['confirm-password'].value='different';
 await first.elements.form.onsubmit({preventDefault(){}});
 assert.equal(first.requests.length,1);assert.equal(first.elements.status.textContent,'Passwords do not match.');
 first.elements['confirm-password'].value='fixture-password';
 await first.elements.form.onsubmit({preventDefault(){}});
 const submitted=first.requests.at(-1);
 assert.equal(submitted.path,'/api/auth/setup');assert.deepEqual(JSON.parse(submitted.options.body),{username:'fixture',password:'fixture-password'});
 assert.equal(first.location.destination,'/setup');
 const resumed=await load({authenticated:false,setup_required:false},{onboarding_required:true});
 await resumed.elements.form.onsubmit({preventDefault(){}});assert.equal(resumed.location.destination,'/setup');
 const existing=await load({authenticated:true,setup_required:false,onboarding_required:true});
 assert.equal(existing.location.destination,'/setup');
 const configured=await load({authenticated:true,setup_required:false,onboarding_required:false});
 assert.equal(configured.location.destination,'/setup');
 const html=fs.readFileSync('service/auth.html','utf8');assert.ok(!html.includes('code-row'));assert.ok(html.includes('Confirm password'));
 console.log('Auth UI passed: password confirmation, code-free setup, resume and safe login return.');
})().catch(error=>{console.error(error);process.exitCode=1;});
