/* No provider credentials, host commands or filesystem paths enter this UI. */
(() => {
  'use strict';
  const el = id => document.getElementById(id);
  let csrf = '', pending = false, current = null, uploading = false, intervalEdited = false;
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
    el('github-check').disabled = el('github-save').disabled = blocked || Boolean(current?.github_updates?.checking);
    el('update').disabled = blocked || !el('release').value;
    el('restore').disabled = blocked || !el('restore-selection').value;
    const transfers = current?.backup_transfer && current.backup_transfer_allowed;
    el('backup-transfer').hidden = !transfers;
    el('transfer-help').hidden = !current?.backup_transfer;
    el('backup-download').disabled = blocked || !el('restore-selection').value;
    el('backup-upload').disabled = blocked || !el('backup-file').files.length;
  }
  function viewerLink() {
    const version = el('viewer-selection').value;
    const link = el('viewer-download');
    link.hidden = !current?.viewer_installer_available;
    link.href = '/downloads/MediaWallDisplay-Setup.exe' + (version ? '?version=' + encodeURIComponent(version) : '');
  }
  el('viewer-selection').onchange = viewerLink;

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
      const github = current.github_updates;
      el('github-updates').hidden = !github;
      el('github-token-settings').hidden = !current.github_token_write;
      el('github-token-transport').hidden = current.backup_transfer_allowed;
      el('github-token-form').hidden = !current.backup_transfer_allowed;
      const viewerVersions = current.viewer_versions || [];
      el('viewer-selection').hidden = el('viewer-version-label').hidden = !viewerVersions.length;
      options('viewer-selection', viewerVersions.map(version => ({
        id:version, label:version === current.viewer_version ? version + ' (latest)' : version
      })), 'No verified installers available');
      viewerLink();
      el('viewer-version').textContent = current.viewer_version
        ? 'Available installer: ' + current.viewer_version
        : current.viewer_installer_available ? 'Installer available' : 'No installer available';
      el('viewer-check-result').textContent = github?.viewer_result || '';
      if (github) {
        const date = value => value ? new Date(value * 1000).toLocaleString() : '—';
        if (!intervalEdited) el('github-interval').value = github.interval;
        el('github-status').textContent = `Last check ${date(github.last)} · Next check ${date(github.next)}. ${github.result}`;
      }
      options('release', current.releases || [], 'No prepared update available');
      const backups=(current.backups || []).map(item=>({...item,label:item.created && item.release ? new Intl.DateTimeFormat('en-GB',{dateStyle:'medium',timeStyle:'short',timeZone:'Europe/Stockholm'}).format(new Date(item.created)) + ' (Stockholm) · ' + item.release : item.label}));
      options('restore-selection', backups, 'No complete backups available');
      el('latest').textContent = backups.length ? 'Latest backup: ' + backups[0].label : 'No backups yet.';
      const op = current.operation;
      const actions={update:'Update',backup:'Backup',restore:'Restore'},states={running:'In progress',succeeded:'Completed',failed:'Failed',interrupted:'Host inspection required'};
      el('operation').textContent = op ? `${actions[op.action] || op.action} — ${states[op.state] || op.state}` : 'No operation yet.';
      el('stages').replaceChildren(...(op?.stages || []).map(stage => { const li=document.createElement('li'); li.textContent=stage; return li; }));
      el('result').textContent = op?.message || '';
      if (pending && (op?.id === pending.request_id || current.received?.includes(pending.request_id))) { if (pending.action === 'github-schedule') intervalEdited=false; pending=false; savePending(); el('retry').hidden=true; el('feedback').textContent=''; }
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
    if (!action.startsWith('github-')) el('operation').closest('section').scrollIntoView({block:'center'});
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
  el('github-interval').onchange = () => { intervalEdited = true; };
  el('github-save').onclick = () => start('github-schedule', el('github-interval').value);
  el('github-check').onclick = () => start('github-check', 'now');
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
  let portableDocument = null, portableConnectionsOnly = false;
  const portableResult = el('portable-result');
  async function portableRequest(action, data) {
    const response = await fetch('/api/settings/portable/' + action, {
      method:'POST', headers:{'Content-Type':'application/json','X-CSRF-Token':csrf}, body:JSON.stringify(data)
    });
    if (!response.ok) throw new Error((await response.json()).error || 'Settings transfer failed.');
    return response;
  }
  el('portable-export-type').onchange = () => {
    el('portable-warning').hidden = el('portable-password-label').hidden = el('portable-export-type').value === 'settings';
  };
  el('portable-export').onclick = async () => {
    const password = el('portable-password');
    try {
      const mode = el('portable-export-type').value;
      const response = await portableRequest('export', {include_credentials:mode === 'complete', api_only:mode === 'api',
        current_password:password.value});
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a'); link.href = url; link.download = mode === 'api' ? 'media-wall-api-connections.json' : 'media-wall-portable-settings.json';
      link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
      portableResult.textContent = mode === 'api' ? 'API connections exported.' : 'Settings exported.';
    } catch (error) { portableResult.textContent = error.message; }
    finally { password.value = ''; }
  };
  el('portable-file').onchange = () => {
    portableDocument = null; el('portable-apply').hidden = true; portableResult.textContent = '';
  };
  el('portable-preview').onclick = async () => {
    const file = el('portable-file').files[0];
    portableDocument = null; el('portable-apply').hidden = true;
    try {
      if (!file || file.size > 16 * 1024 * 1024) throw new Error('Choose a Media Wall settings JSON file up to 16 MB.');
      const document = JSON.parse(await file.text());
      const result = await portableRequest('import', {action:'preview', document}).then(response => response.json());
      if (el('portable-file').files[0] !== file) return;
      portableDocument = document;
      portableConnectionsOnly = Array.isArray(result.providers);
      el('portable-apply').textContent = portableConnectionsOnly ? 'Import API connections' : 'Replace settings';
      portableResult.textContent = portableConnectionsOnly
        ? 'Update saved connections for: ' + result.providers.join(', ') + '.'
        : `Replace settings with ${result.displays} displays, ${result.players} players and ${result.logos} custom logos.`
          + (result.missing_credentials.length ? ' Review credentials for: ' + result.missing_credentials.join(', ') + '.' : '');
      el('portable-apply').hidden = false;
    } catch (error) { portableResult.textContent = error.message; }
  };
  el('portable-apply').onclick = async () => {
    if (!portableDocument || !confirm(portableConnectionsOnly
      ? 'Update the listed API connections on this server?' : 'Replace the settings on this server?')) return;
    el('portable-apply').disabled = true;
    try {
      await portableRequest('import', {action:'apply', document:portableDocument});
      el('portable-file').value = ''; portableDocument = null;
      el('portable-apply').hidden = true; portableResult.textContent = portableConnectionsOnly ? 'API connections imported.' : 'Settings imported.';
    } catch (error) { portableResult.textContent = error.message; }
    finally { el('portable-apply').disabled = false; }
  };
  el('github-token-form').onsubmit = async event => {
    event.preventDefault();
    const form = event.currentTarget;
    const input = el('github-token');
    const button = form.querySelector('button');
    const feedback = el('github-token-feedback');
    const token = input.value.trim();
    input.value = '';
    button.disabled = true;
    feedback.textContent = 'Verifying token with GitHub…';
    try {
      const response = await fetch('/api/maintenance/github-token', {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf},
        body: JSON.stringify({token})
      });
      const result = await response.json();
      if (!response.ok) throw new Error(result.error || 'The token could not be saved.');
      feedback.textContent = 'GitHub token verified and saved.';
    } catch (error) {
      feedback.textContent = error.message || 'The token could not be saved.';
    } finally {
      button.disabled = false;
    }
  };
  el('release').onchange=buttons; el('restore-selection').onchange=buttons;
  refresh(); setInterval(refresh,3000);
})();
