'use strict';
// Shared DOM rendering; no HA addresses, credentials or arbitrary image URLs.
globalThis.WatercanUI = (() => {
  const clock=()=>globalThis.performance?.now?.()??Date.now();
  const timing=(event,start,fields={})=>(globalThis.PerformanceLogs?.record??(item=>console.info('[timing]',item)))({event,seconds:Number(((clock()-start)/1000).toFixed(4)),...fields});
  function message(plant) {
    const joined=plant.messages.join('; ');
    return joined.length<=24?joined:plant.messages[Math.floor(Date.now()/5000)%plant.messages.length];
  }
  function notice(data) {
    if(data.connecting)return 'Connecting to Home Assistant';
    if(data.stale)return 'Showing last known status — '+new Date(data.last_success*1000).toLocaleString();
    if(!data.plants.length)return 'No plants found';
    const warnings=data.plants.filter(p=>p.severity==='warning').length;
    return warnings+' plants need attention';
  }
  function create(container,status,thumbnail) {
    let plants=[],rows=new Map();
    function paint(){for(const plant of plants){const row=rows.get(plant.entity_id);if(row)row.children[3].textContent=message(plant);}}
    setInterval(paint,1000);
    function update(data) {
      const started=clock();
      plants=data.plants;status.textContent=notice(data);
      const active=new Set(plants.map(p=>p.entity_id));
      for(const [id,row] of rows)if(!active.has(id)){row.remove();rows.delete(id);}
      for(const plant of plants) {
        let row=rows.get(plant.entity_id);
        if(!row){row=document.createElement('article');row.className='plant-row';
          const image=document.createElement('img');image.alt='';image.width=48;image.height=48;
          image.onerror=()=>{image.hidden=true;};
          row.append(image,document.createElement('span'),document.createElement('span'),document.createElement('span'));
          row.children[1].className='plant-number';row.children[2].className='plant-name';row.children[3].className='plant-status';rows.set(plant.entity_id,row);
        }
        row.children[1].textContent=String(plant.number);row.children[2].textContent=plant.name;
        row.children[3].className='plant-status '+plant.severity;
        const image=row.children[0],key=plant.thumbnail_version;
        if(image.dataset.version!==key){image.dataset.version=key;image.hidden=false;
          const imageStarted=clock();
          image.onload=()=>timing('plant.browser_thumbnail_load',imageStarted,{plant:plant.entity_id});
          image.onerror=()=>{image.hidden=true;timing('plant.browser_thumbnail_load',imageStarted,{plant:plant.entity_id,outcome:'failed'});};
          image.src=thumbnail+'?'+new URLSearchParams({entity:plant.entity_id,v:key||''});}
        row.title=plant.name+' — '+plant.messages.join('; ');container.append(row);
      }
      paint();
      const changed=plants.map(p=>p.entity_id+':'+p.thumbnail_version+':'+p.severity).join('|');
      if(changed!==update.lastSignature){timing('plants.browser_dom_render',started,{plants:plants.length});update.lastSignature=changed;}
      return {images:plants.map(p=>rows.get(p.entity_id).children[0]),pending:data.connecting||plants.some(p=>p.thumbnail_status==='pending'),degraded:data.stale||plants.some(p=>['placeholder','failed'].includes(p.thumbnail_status))};
    }
    return {update,paint};
  }
  return {create};
})();
