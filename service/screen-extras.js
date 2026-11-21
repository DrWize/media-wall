(function(root){
  'use strict';
  const fields=['modules','plants_enabled','weather_enabled','idle_weather_entity','weather_location_name','weather_timezone'];
  const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function added(display,feature){return feature==='plants'?(display.modules||[]).includes('watercan'):!!display.idle_weather_entity;}
  function status(display,feature){return !added(display,feature)?'Not added':display[feature+'_enabled']===false?'Disabled':'Enabled';}
  function patch(display,feature){
    const keys=feature==='plants'?['modules','plants_enabled']:feature==='weather'?fields.filter(k=>k!=='modules'&&k!=='plants_enabled'):fields;
    return Object.fromEntries(keys.filter(k=>k in display).map(k=>[k,structuredClone(display[k])]));
  }
  function transition(display,feature,action){
    const next=structuredClone(display);
    if(feature==='plants'){
      const modules=new Set(next.modules||['media']);modules.add('media');
      if(action==='remove')modules.delete('watercan');else modules.add('watercan');
      next.modules=[...modules];
    }else if(action==='remove'){next.idle_weather_entity='';next.weather_location_name='';}
    if(feature==='weather'&&action==='enable'&&!next.idle_weather_entity)throw Error('Choose a Home Assistant weather entity first.');
    next[feature+'_enabled']=action==='add'||action==='enable';
    return next;
  }
  function mount(host,options){
    let display=structuredClone(options.display),entities=null,form=false,formExisting=false,busy=false,alive=true,message='',request=0;
    const $=id=>host.querySelector('[data-extra="'+id+'"]');
    function collect(){
      if(form&&$('entity')){
        display.idle_weather_entity=$('entity').value;
        display.weather_location_name=$('place').value.trim();
        display.weather_timezone=$('zone').value.trim();
        if(!formExisting&&display.idle_weather_entity)display.weather_enabled=true;
      }
      return patch(display);
    }
    async function change(next,feature){
      busy=true;render();
      try{
        if(options.commit)next=await options.commit(patch(next,feature))||next;
        display=structuredClone(next);form=false;message=options.commit?'Screen extras saved.':'Choose Save screen to apply these changes.';
        options.changed?.(patch(display));
      }catch(error){message=error.message;}
      finally{busy=false;if(alive)render();}
    }
    async function discover(feature){
      if(feature==='weather'&&!form)formExisting=added(display,'weather');
      const run=++request;busy=true;message='Loading Home Assistant entities…';render();
      try{
        const data=await options.api('/api/settings/extras');
        if(!alive||run!==request)return;
        entities=data;message='';
        if(feature==='plants'){
          if(!data.plants.length)message='No plants found. Add plant entities in Home Assistant, then retry.';
          else{return await change(transition(display,'plants','add'),'plants');}
        }else{
          form=true;
          if(!data.weather.length)message='No weather entities found. Add a weather integration in Home Assistant, then retry.';
        }
      }catch(error){if(alive&&run===request)message=error.message;}
      finally{if(alive&&run===request){busy=false;render();}}
    }
    function render(){
      if(!alive)return;
      const controls=feature=>{
        const state=status(display,feature),label=feature==='plants'?'Plants':'Weather';
        return `<section class="screen-extra"><div class="screen-extra-heading"><h3>${label}</h3><span>${state}</span></div><p>${feature==='plants'?'The complete Home Assistant plant overview.':'Weather for this screen’s chosen location.'}</p><div class="screen-extra-actions">${!added(display,feature)?`<button type="button" data-action="add" data-feature="${feature}">Add ${label.toLowerCase()}</button>`:`<button type="button" data-action="${state==='Disabled'?'enable':'disable'}" data-feature="${feature}">${state==='Disabled'?'Enable':'Disable'}</button>${feature==='weather'?'<button type="button" data-action="configure" data-feature="weather">Configure weather</button>':''}<button type="button" data-action="remove" data-feature="${feature}">Remove</button>`}</div></section>`;
      };
      let weather='';
      if(form){
        const choices=entities?.weather||[];
        const selected=display.idle_weather_entity||'';
        weather=`<div class="screen-extra-config"><label>Home Assistant weather<select data-extra="entity"><option value="">Choose weather</option>${choices.map(e=>`<option value="${escape(e.entity)}">${escape(e.label)} (${escape(e.entity)})${e.available===false?' — unavailable':''}</option>`).join('')}${selected&&!choices.some(e=>e.entity===selected)?`<option value="${escape(selected)}">${escape(selected)} (saved; not listed)</option>`:''}</select></label><label>Forecast place label<input data-extra="place"></label><label>Forecast timezone<input data-extra="zone"></label><div class="screen-extra-actions"><button type="button" data-extra="save">${added(display,'weather')?'Save weather':'Add weather'}</button><button type="button" data-extra="refresh">Refresh entities</button><button type="button" data-extra="cancel">Cancel</button></div></div>`;
      }
      host.innerHTML=`<h2>Screen extras</h2>${controls('plants')}${controls('weather')}${weather}<p class="screen-extra-status" role="status">${escape(message)}</p>`;
      if(form){
        $('entity').value=display.idle_weather_entity||'';$('place').value=display.weather_location_name||'';$('zone').value=display.weather_timezone||display.clock_timezone||'Europe/Stockholm';
        $('save').onclick=()=>{
          const previous=structuredClone(display);collect();
          if(!display.idle_weather_entity){display=previous;message='Choose a Home Assistant weather entity.';render();return;}
          const next=transition(display,'weather',formExisting?(previous.weather_enabled===false?'disable':'enable'):'add');display=previous;change(next,'weather');
        };
        $('refresh').onclick=()=>{collect();discover('weather');};
        $('cancel').onclick=()=>{form=false;message='';render();};
        for(const id of ['entity','place','zone'])$(id).oninput=()=>{if(!options.commit){collect();options.changed?.(patch(display));}};
      }
      host.querySelectorAll('[data-action]').forEach(button=>{
        button.disabled=busy;
        button.onclick=()=>{
          const {feature,action}=button.dataset;
          if(action==='add'||action==='configure')discover(feature);
          else change(transition(display,feature,action),feature);
        };
      });
      host.querySelectorAll('input,select,[data-extra]').forEach(input=>{if('disabled' in input)input.disabled=busy;});
    }
    render();
    return {collect,destroy(){alive=false;request++;}};
  }
  const api={added,status,patch,transition,mount};
  if(typeof module!=='undefined')module.exports=api;else root.MediaWallScreenExtras=api;
})(typeof window==='undefined'?globalThis:window);
