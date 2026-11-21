'use strict';
const byId = id => document.getElementById(id);
let setup = false;
function returnPath() {
  const next = new URLSearchParams(location.search).get('next');
  if (!next || !next.startsWith('/') || next.startsWith('//') || next.includes('\\')) return '/setup';
  try {
    const target = new URL(next, location.origin);
    return target.origin === location.origin && target.pathname !== '/login'
      ? target.pathname + target.search + target.hash : '/setup';
  } catch { return '/setup'; }
}
async function initialize() {
  const response = await fetch('/api/auth/status');
  const status = await response.json();
  if (status.authenticated) { location.replace(status.onboarding_required ? '/setup' : returnPath()); return; }
  setup = status.setup_required;
  byId('confirm-row').hidden = !setup;
  byId('confirm-password').required = setup;
  byId('submit').textContent = setup ? 'Create account' : 'Sign in';
  byId('title').textContent = setup ? 'Create your account' : 'Sign in';
  byId('intro').textContent = setup ? 'Choose your username and password to get started.' : 'Sign in to your Media Wall.';
  byId('username').autocomplete = setup ? 'off' : 'username';
  byId('password').autocomplete = setup ? 'new-password' : 'current-password';
  if (setup) {
    byId('username').minLength = 3;
    byId('password').minLength = 10;
  }
}
byId('form').onsubmit = async event => {
  event.preventDefault(); byId('status').textContent = 'Checking…';
  const body = {username: byId('username').value, password: byId('password').value};
  if (setup && body.password !== byId('confirm-password').value) {
    byId('status').textContent = 'Passwords do not match.'; return;
  }
  try {
    const response = await fetch(setup ? '/api/auth/setup' : '/api/auth/login', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Sign-in failed');
    location.replace(setup || data.onboarding_required ? '/setup' : returnPath());
  } catch (error) { byId('status').textContent = error.message; }
};
initialize().catch(() => { byId('status').textContent = 'The server is unavailable. Reload to retry.'; });
