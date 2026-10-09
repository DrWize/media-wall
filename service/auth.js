'use strict';
const byId = id => document.getElementById(id);
let setup = false;
function returnPath() {
  const next = new URLSearchParams(location.search).get('next');
  if (!next || !next.startsWith('/') || next.startsWith('//') || next.includes('\\')) return '/';
  try {
    const target = new URL(next, location.origin);
    return target.origin === location.origin && target.pathname !== '/login'
      ? target.pathname + target.search + target.hash : '/';
  } catch { return '/'; }
}
async function initialize() {
  const response = await fetch('/api/auth/status');
  const status = await response.json();
  if (status.authenticated) { location.replace(returnPath()); return; }
  setup = status.setup_required;
  byId('code-row').hidden = !setup;
  byId('title').textContent = setup ? 'Create administrator' : 'Sign in';
  byId('intro').textContent = setup ? 'Enter the one-time code printed in the server startup log, then create the local administrator account.' : 'Sign in to open the live media preview and settings.';
  byId('username').autocomplete = setup ? 'off' : 'username';
  byId('password').autocomplete = setup ? 'new-password' : 'current-password';
}
byId('form').onsubmit = async event => {
  event.preventDefault(); byId('status').textContent = 'Checking…';
  const body = {username: byId('username').value, password: byId('password').value};
  if (setup) body.code = byId('code').value;
  try {
    const response = await fetch(setup ? '/api/auth/setup' : '/api/auth/login', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Sign-in failed');
    location.replace(setup ? '/admin?first=1' : returnPath());
  } catch (error) { byId('status').textContent = error.message; }
};
initialize().catch(() => { byId('status').textContent = 'The server is unavailable. Reload to retry.'; });
