'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const context=vm.createContext({Uint8Array,String,encodeURIComponent,btoa:s=>Buffer.from(s,'binary').toString('base64')});
vm.runInContext(fs.readFileSync('service/channel-logos.js','utf8'),context);
function root(){
  const elements={};let html='';
  const result={isConnected:true,querySelector:id=>elements[id.slice(1)],querySelectorAll:()=>[],
    get innerHTML(){return html;},set innerHTML(value){html=value;for(const id of ['logo-identity','logo-custom','logo-name','logo-kind','logo-file','logo-upload','logo-status'])elements[id]={value:id==='logo-identity'?'0':'',files:[],disabled:false};elements.etails={open:false};},elements};
  result.querySelector=selector=>selector==='details'?elements.etails:elements[selector.slice(1)];return result;
}
(async()=>{
  const view=root(),requests=[];let fail=false;
  const api=async(path,data)=>{requests.push({path,data});if(path==='/api/channel-logos')return {identities:[{kind:'app_name',value:'TV4',label:'TV4 / TV4 Play'}],logos:[]};if(fail)throw Error('The JPG could not be opened.');return {ok:true};};
  await context.ChannelLogoUI.mount(view,api);
  assert.match(view.innerHTML,/TV4 \/ TV4 Play/);assert.match(view.innerHTML,/Programme artwork returns automatically/);
  await view.elements['logo-upload'].onclick();assert.match(view.elements['logo-status'].textContent,/Choose a JPG/);
  view.elements['logo-file'].files=[{size:3,arrayBuffer:async()=>Uint8Array.from([1,2,3]).buffer}];
  await view.elements['logo-upload'].onclick();
  const upload=requests.find(r=>r.path==='/api/channel-logos/upload');assert.equal(upload.data.kind,'app_name');assert.equal(upload.data.value,'TV4');assert.equal(upload.data.jpg,'AQID');
  assert.match(view.elements['logo-status'].textContent,/Logo saved/);assert.equal(view.elements.etails.open,true);
  view.elements['logo-file'].files=[{size:3,arrayBuffer:async()=>new ArrayBuffer(3)}];fail=true;await view.elements['logo-upload'].onclick();assert.match(view.elements['logo-status'].textContent,/could not be opened/);assert.equal(view.elements['logo-upload'].disabled,false);
  view.elements['logo-identity'].value='custom';view.elements['logo-identity'].onchange();assert.equal(view.elements['logo-custom'].hidden,false);
  const detached=root();detached.isConnected=false;await context.ChannelLogoUI.mount(detached,api);assert.equal(detached.innerHTML,'');
  console.log('Channel logo UI passed: TV4 defaults, JPG upload encoding, validation/error recovery, custom identity and detached-tab handling.');
})().catch(error=>{console.error(error);process.exitCode=1;});
