'use strict';
globalThis.ChannelLogoUI={async mount(root,api){
  const escape=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let data;
  try{data=await api('/api/channel-logos');}catch(error){root.textContent=error.message;return;}
  if(!root.isConnected)return;
  root.innerHTML=`<details class="optional"><summary>Channel and app logos <span>Optional</span></summary><p>When programme artwork is unavailable, show your channelâ€™s logo. Choose a PNG or JPG once; it works on every display. Programme artwork returns automatically when available.</p><label>Channel or app<select id="logo-identity">${data.identities.map((item,i)=>`<option value="${i}">${escape(item.label)}</option>`).join('')}<option value="custom">Another channel or app</option></select></label><div id="logo-custom" hidden><label>Name as reported by your player<input id="logo-name" placeholder="Channel or app name"></label><label>Match<select id="logo-kind"><option value="app_name">App name</option><option value="channel">Channel name</option></select></label></div><label>Logo PNG or JPG (up to 2 MB, 512–1024 px recommended)<input id="logo-file" type="file" accept=".png,.jpg,.jpeg,image/png,image/jpeg"></label><button id="logo-upload" type="button">Save logo</button><p id="logo-status" role="status"></p><div id="saved-logos">${data.logos.map(item=>`<div class="row"><img src="/api/channel-logos/image?id=${encodeURIComponent(item.id)}&amp;preview=1" alt="${escape(item.value)} logo" style="width:80px;height:80px;object-fit:contain"><span>${escape(item.value)}</span><button type="button" data-remove-logo="${escape(item.id)}">Remove</button></div>`).join('')}</div></details>`;
  const el=id=>root.querySelector('#'+id);
  el('logo-identity').onchange=()=>el('logo-custom').hidden=el('logo-identity').value!=='custom';
  el('logo-upload').onclick=async()=>{
    const button=el('logo-upload'),status=el('logo-status'),file=el('logo-file').files[0];
    if(!file||file.size>2*1024*1024){status.textContent='Choose a PNG or JPG of at most 2 MB.';return;}
    const selected=el('logo-identity').value;
    const target=selected==='custom'?{kind:el('logo-kind').value,value:el('logo-name').value}:data.identities[Number(selected)];
    button.disabled=true;status.textContent='Saving logoâ€¦';
    try{
      const bytes=new Uint8Array(await file.arrayBuffer());let binary='';
      for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
      await api('/api/channel-logos/upload',{kind:target.kind,value:target.value,image:btoa(binary)});
      await this.mount(root,api);const details=root.querySelector('details');if(details)details.open=true;
      root.querySelector('#logo-status').textContent='Logo saved. It is used when programme artwork is unavailable.';
    }catch(error){status.textContent=error.message;}finally{button.disabled=false;}
  };
  root.querySelectorAll('[data-remove-logo]').forEach(button=>button.onclick=async()=>{
    button.disabled=true;
    try{await api('/api/channel-logos/remove',{id:button.dataset.removeLogo});await this.mount(root,api);root.querySelector('details').open=true;}
    catch(error){el('logo-status').textContent=error.message;button.disabled=false;}
  });
}};
