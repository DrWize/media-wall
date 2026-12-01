'use strict';

{
  const button = document.getElementById('check-for-update');
  const status = document.getElementById('update-check-status');
  const review = document.getElementById('review-updates');

  async function request(path, options) {
    const response = await fetch(path, {cache: 'no-store', ...options});
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || 'The update check could not be completed.');
    return result;
  }

  function githubStatus(maintenance) {
    if (!maintenance.available) throw new Error(maintenance.message || 'Maintenance is unavailable.');
    if (!maintenance.github_updates) {
      throw new Error('GitHub release checks need to be configured on the Media Wall host.');
    }
    return maintenance.github_updates;
  }

  button.addEventListener('click', async () => {
    button.disabled = true;
    review.hidden = true;
    status.hidden = false;
    status.textContent = 'Checking GitHub for updates…';
    try {
      const auth = await request('/api/auth/status');
      if (!auth.authenticated) throw new Error('Sign in again to check for updates.');

      const before = githubStatus(await request('/api/maintenance'));
      if (before.checking) throw new Error('A GitHub check is already running. See Updates & recovery.');

      const bytes = crypto.getRandomValues(new Uint8Array(16));
      const requestId = Array.from(bytes, byte => byte.toString(16).padStart(2, '0')).join('');
      await request('/api/maintenance', {
        method: 'POST',
        headers: {'Content-Type': 'application/json', 'X-CSRF-Token': auth.csrf},
        body: JSON.stringify({action: 'github-check', target: 'now', request_id: requestId})
      });

      for (let attempt = 0; attempt < 60; attempt += 1) {
        await new Promise(resolve => setTimeout(resolve, 2000));
        const current = await request('/api/maintenance');
        const result = githubStatus(current);
        if (!result.checking && result.last !== before.last && current.received?.includes(requestId)) {
          status.textContent = result.result || 'The GitHub check completed.';
          review.hidden = !current.releases?.length;
          return;
        }
      }
      status.textContent = 'The check was requested. See Updates & recovery for its status.';
      review.hidden = false;
    } catch (error) {
      status.textContent = error.message || 'The update check could not be completed.';
      review.hidden = false;
    } finally {
      button.disabled = false;
    }
  });
}
