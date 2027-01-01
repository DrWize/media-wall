'use strict';

const collect = document.querySelector('#collect');
const clear = document.querySelector('#clear-history');
const status = document.querySelector('#history-status');
const entries = document.querySelector('#history-entries');
let csrf;
let current;

async function request(path, options) {
  const res = await fetch(path, options);
  if (res.status === 401) {
    location.assign('/login');
    throw new Error('Sign in to view history.');
  }
  const payload = await res.json();
  if (!res.ok) throw new Error(payload.error || 'Recently played is unavailable.');
  return payload;
}

function element(tag, value, className) {
  const node = document.createElement(tag);
  if (value) node.textContent = value;
  if (className) node.className = className;
  return node;
}

function card(entry) {
  const item = element('li');
  const artwork = element('div', null, 'history-image');
  const placeholder = () => { artwork.textContent = 'Artwork unavailable'; };
  if (entry.has_image) {
    const image = element('img');
    image.alt = '';
    image.loading = 'lazy';
    image.onerror = placeholder;
    image.src = '/api/playback-history?image=' + encodeURIComponent(entry.id);
    artwork.append(image);
  } else {
    placeholder();
  }
  const details = element('div', null, 'history-details');
  const category = {movie: 'Movie', episode: 'Episode', track: 'Track'}[entry.kind];
  details.append(element('h2', entry.title), element('p', category));
  if (entry.detail) details.append(element('p', entry.detail));
  details.append(element('p', entry.source));
  const date = new Date(entry.started * 1000);
  const time = element('time', date.toLocaleString());
  time.dateTime = date.toISOString();
  details.append(time);
  item.append(artwork, details);
  return item;
}

function show(payload) {
  current = payload;
  collect.checked = payload.enabled;
  collect.disabled = false;
  clear.disabled = !payload.entries.length;
  status.textContent = payload.entries.length ? '' : 'No playback history yet.';
  entries.replaceChildren(...payload.entries.map(card));
}

async function change(data) {
  collect.disabled = true;
  clear.disabled = true;
  try {
    show(await request('/api/playback-history', {
      method: 'POST',
      headers: {'Content-Type': 'application/json', 'X-CSRF-Token': csrf},
      body: JSON.stringify(data),
    }));
  } catch (error) {
    show(current);
    status.textContent = error.message;
  }
}

collect.onchange = () => change({action: 'configure', enabled: collect.checked});
clear.onclick = () => {
  if (window.confirm('Clear all recently played entries and saved thumbnails?')) change({action: 'clear'});
};
request('/api/auth/status').then(auth => {
  csrf = auth.csrf;
  return request('/api/playback-history');
}).then(show).catch(error => { status.textContent = error.message; });
