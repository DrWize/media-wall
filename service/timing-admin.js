'use strict';
(()=>{
  const get=id=>document.getElementById(id);
  let busy=false;
  async function refresh(){
    if(busy)return;busy=true;
    get('timing-refresh').disabled=true;
    try{
      const response=await fetch('/api/timings?limit=200&category='+encodeURIComponent(get('timing-category').value));
      if(response.status===401){get('timing-status').textContent='Sign in again to view logs.';get('timing-auto').checked=false;return;}
      if(!response.ok)throw Error('Logs unavailable. Try refreshing.');
      const data=await response.json();
      const duration=value=>typeof value==='number'?value.toFixed(4)+' s':'—';
      const rows=data.records.map(item=>{
        const row=document.createElement('tr');
        for(const value of [new Date(item.timestamp).toLocaleString(),item.event,Number(item.seconds).toFixed(4)+' s',item.display||item.plant||item.source||'—',item.origin+(item.instance?' · '+item.instance.slice(0,8):''),item.outcome||(item.storage_error?'SD error':'—'),duration(item.preparation_seconds),duration(item.selection_wait_seconds),duration(item.render_report_seconds),item.cache_hits===undefined?'—':item.cache_hits+' / '+item.cache_misses,item.operation_id?.slice(0,8)||'—']){
          const cell=document.createElement('td');cell.textContent=value;row.append(cell);
        }
        return row;
      });
      get('timing-rows').replaceChildren(...rows);
      get('timing-status').textContent=data.records.length?'Latest '+data.records.length+' records · updated '+new Date().toLocaleTimeString():'No timings recorded yet.';
    }catch(error){get('timing-status').textContent=error.message;}
    finally{busy=false;get('timing-refresh').disabled=false;}
  }
  get('timing-refresh').onclick=refresh;
  get('timing-category').onchange=refresh;
  get('timing-auto').onchange=()=>{if(get('timing-auto').checked)refresh();};
  setInterval(()=>{if(get('timing-auto').checked&&!document.hidden)refresh();},5000);
  refresh();
})();
