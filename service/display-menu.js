'use strict';
// The server prefixes this script with the canonical display_menu.json spec.
globalThis.DisplayMenu = (() => {
  const spec = globalThis.MediaWallMenuSpec;
  function timings(data, previous = spec) {
    return {
      menu_timeout_seconds: Number(data.menu_timeout_seconds) || previous.menu_timeout_seconds,
      source_rotation_seconds: Number(data.source_rotation_seconds) || previous.source_rotation_seconds
    };
  }
  function paint(get, view, plants, weather) {
    for (const item of spec.pages) {
      const button = get('module-' + item.key);
      if (!button) continue;
      button.textContent = item.label;
      button.hidden = item.key === 'media' ? !(plants || weather) : item.key === 'watercan' ? !plants : !weather;
      button.disabled = item.key === view;
      button.setAttribute('aria-pressed', String(item.key === view));
    }
  }
  return {spec, timings, paint};
})();
