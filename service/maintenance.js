/* No provider credentials, host commands or filesystem paths enter this UI. */
(() => {
  'use strict';
  const el = id => document.getElementById(id);
  let csrf = '', pending = false, current = null, uploading = false;
  const savePending = () => { try { if(pending)sessionStorage.setItem('maintenance-request',JSON.stringify(pending));else sessionStorage.removeItem('maintenance-request'); } catch {} };
  function options(id, items, empty) {
    const select = el(id), previous = select.value;
    select.replaceChildren();
    for (const item of items) {
      const option = document.createElement('option'); option.value = item.id;
      option.textContent = item.label || item.id; select.append(option);
    }
    if (!items.length) { const option = document.createElement('option'); option.value = ''; option.textContent = empty; select.append(option); }
    if (items.some(item => item.id === previous)) select.value = previous;
  }
  function buttons() {
    const blocked = pending || uploading || !current?.available || ['running', 'interrupted'].includes(current?.operation?.state);
    el('backup').disabled = blocked;
    el('update').disabled = blocked || !el('release').value;
    el('restore').disabled = blocked || !el('restore-selection').value;
    const transfers = current?.backup_transfer && current.backup_transfer_allowed;
    el('backup-transfer').hidden = !transfers;
    el('transfer-help').hidden = !current?.backup_transfer;
    el('backup-download').disabled = blocked || !el('restore-selection').value;
    el('backup-upload').disabled = blocked || !el('backup-file').files.length;
  }
  async function refresh() {
    try {
      const auth = await fetch('/api/auth/status', {cache:'no-store'}).then(r => r.json());
      if (!auth.authenticated) { el('connection').replaceChildren(); const link=document.createElement('a'); link.href='/login?next=/maintenance'; link.textContent='Sign in again to view maintenance'; el('connection').append(link); current=null; buttons(); return; }
      csrf = auth.csrf;
      const response = await fetch('/api/maintenance', {cache:'no-store'});
      if (!response.ok) throw new Error('Connection unavailable');
      current = await response.json();
      el('connection').textContent = current.available ? 'Connected to host maintenance' : current.message;
      el('installed').textContent = current.installed || 'Unavailable';
      options('release', current.releases || [], 'No prepared update available');
      const backups=(current.backups || []).map(item=>({...item,label:item.created && item.release ? new Intl.DateTimeFormat('en-GB',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Stockholm'}).format(new Date(item.created)) + ' (Stockholm) · ' + item.release : item.label}));
      options('restore-selection', backups, 'No complete backups available');
      el('latest').textContent = backups.length ? 'Latest backup: ' + backups[0].label : 'No backups yet.';
      const op = current.operation;
      const actions={update:'Update',backup:'Backup',restore:'Restore'},states={running:'In progress',succeeded:'Completed',failed:'Failed',interrupted:'Host inspection required'};
      el('operation').textContent = op ? `${actions[op.action] || op.action} — ${states[op.state] || op.state}` : 'No operation yet.';
      el('stages').replaceChildren(...(op?.stages || []).map(stage => { const li=document.createElement('li'); li.textContent=stage; return li; }));
      el('result').textContent = op?.message || '';
      if (pending && (op?.id === pending.request_id || current.received?.includes(pending.request_id))) { pending=false; savePending(); el('retry').hidden=true; el('feedback').textContent=''; }
      buttons();
    } catch {
      current=null; buttons(); el('connection').textContent='Waiting for Media Wall to reconnect… The host continues any accepted operation. Do not start another operation.';
    }
  }
  async function start(action, target) {
    if (pending) return;
    const bytes=new Uint8Array(16); crypto.getRandomValues(bytes);
    const request_id=Array.from(bytes, b=>b.toString(16).padStart(2,'0')).join('');
    pending={action,target,request_id}; savePending(); buttons();
    el('operation').closest('section').scrollIntoView({block:'center'});
    await submitPending();
  }
  async function submitPending() {
    if(!pending)return;
    el('retry').hidden=true; el('feedback').textContent='';
    try {
      const response=await fetch('/api/maintenance', {method:'POST',headers:{'Content-Type':'application/json','X-CSRF-Token':csrf},body:JSON.stringify(pending)});
      const result=await response.json();
      if (!response.ok) { pending=false; savePending(); el('feedback').textContent=result.error || 'Action could not be started'; buttons(); return; }
      el('operation').textContent='Request queued. Waiting for host…';
    } catch { el('feedback').textContent='Connection interrupted. You can retry this same request safely; it will not run twice.'; el('retry').hidden=false; }
    await refresh();
  }
  try {pending=JSON.parse(sessionStorage.getItem('maintenance-request')) || false;} catch {}
  el('retry').hidden=!pending; el('retry').onclick=submitPending;
  el('update').onclick=()=>start('update',el('release').value);
  el('backup').onclick=()=>start('backup','');
  el('restore').onclick=()=>{
    if (window.confirm(el('restore-warning').textContent)) start('restore',el('restore-selection').value);
  };
  el('backup-download').onclick=()=>{
    const link=document.createElement('a');
    link.href='/api/maintenance/backup?id='+encodeURIComponent(el('restore-selection').value);
    link.download='';
    link.click();
  };
  el('backup-file').onchange=buttons;
  el('backup-upload').onclick=async ()=>{
    const file=el('backup-file').files[0];
    if (!file || uploading) return;
    uploading=true; buttons();
    el('transfer-result').textContent='Uploading and validating backup…';
    try {
      const response=await fetch('/api/maintenance/backup', {method:'POST', headers:{'X-CSRF-Token':csrf}, body:file});
      const record=await response.json();
      if (!response.ok) throw new Error(record.error || 'Backup upload failed.');
      await refresh();
      el('restore-selection').value=record.id;
      const date=new Intl.DateTimeFormat('en-GB',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Stockholm'}).format(new Date(record.created));
      el('transfer-result').textContent=`Verified backup from ${record.source}, release ${record.release}, ${date} (Stockholm), ${new Intl.NumberFormat('en-GB').format(record.size)} bytes. Select Restore this backup to continue.`;
    } catch (error) {
      el('transfer-result').textContent=error.message;
    } finally {
      uploading=false; buttons();
    }
  };
  el('release').onchange=buttons; el('restore-selection').onchange=buttons;
  refresh(); setInterval(refresh,3000);
})();
