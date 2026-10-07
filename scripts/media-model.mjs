// Reuse the live wall's pure selection functions without running its browser UI.
// The module remains on the HA share: no private entity mapping is copied here.
import fs from 'node:fs';
import readline from 'node:readline';
globalThis.HTMLElement = class {};
globalThis.customElements = {define() {}, get() {return undefined;}};
const root = process.argv[2] || 'Z:/';
const source = fs.readFileSync(`${root}/www/media-wall-card.js`, 'utf8');
const {streamsFor, pauseStreams} = await import(`data:text/javascript;base64,${Buffer.from(source).toString('base64')}`);
const dashboard = JSON.parse(fs.readFileSync(`${root}/.storage/lovelace.media_wall`, 'utf8'));
function findCard(value) {
  if (!value || typeof value !== 'object') return null;
  if (value.type === 'custom:media-wall-card') return value;
  for (const child of Object.values(value)) {
    const found = findCard(child);
    if (found) return found;
  }
  return null;
}
const config = findCard(dashboard);
if (!config) throw new Error('Media wall card configuration was not found');
const history = new Map();
for await (const line of readline.createInterface({input:process.stdin})) {
  try {
    const states = Object.fromEntries(JSON.parse(line).map(s => [s.entity_id,s]));
    const streams = pauseStreams(streamsFor(states, config.sources, config.tmdb_identities), config.sources, states, history);
    process.stdout.write(JSON.stringify(streams) + '\n');
  } catch {
    process.stdout.write(JSON.stringify({error:'Media model failed'}) + '\n');
  }
}
