'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
(async()=>{
 const elements={};const location={search:'',origin:'http://localhost:8080',replace:value=>location.destination=value};
 const context=vm.createContext({document:{getElementById:id=>elements[id]||(elements[id]={value:'',hidden:false})},location,URL,URLSearchParams,
 fetch:async()=>({ok:true,json:async()=>({authenticated:false,setup_required:false})})});
 vm.runInContext(fs.readFileSync('service/auth.js','utf8'),context);
 await new Promise(resolve=>setImmediate(resolve));
 const link='/api/artwork/original?source=plex-htpc&kind=live&version=test';
 location.search='?next='+encodeURIComponent(link);
 assert.equal(vm.runInContext('returnPath()',context),link);
 await elements.form.onsubmit({preventDefault(){}});assert.equal(location.destination,link);
 for(const invalid of ['https://evil.test','//evil.test','/\\evil.test','/login?next=x']){
  location.search='?next='+encodeURIComponent(invalid);assert.equal(vm.runInContext('returnPath()',context),'/');
 }
 console.log('Auth return checks passed: login returns to artwork and rejects external/looping redirects.');
})().catch(error=>{console.error(error);process.exitCode=1;});
