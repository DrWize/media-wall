# Local first-run testing - 2026-10-09

Test URL: http://127.0.0.1:8081/login?next=/admin

This is the inherited account/Admin flow, not the planned media-first onboarding wizard. It runs only on this Windows machine, bound to loopback, with its own fresh .local/onboarding-test-20261009/data and a Web-only example. No provider credentials have been prefilled/imported.

## Start here

Open the ignored local .local/manual-testing/START-HERE.txt for the one-time setup code, then create your own test administrator. The adjacent credentials.txt contains only the requested existing HA/TMDB/Plex credentials plus optional MQTT connection details. The directory's Windows ACL restricts it to the current user. These files are private, ignored and not included in releases.

Enter connections by hand in Admin. Existing credentials are confirmed configured, but no connection test was run against those providers during instance creation. The old service's public settings were compared before/after retrieval and stayed unchanged.

- Home Assistant: enter URL/token, Test, then Save and apply. Required for discovery.
- TMDB: enter API Read Access Token, Test, then save. Optional media artwork.
- Plex: current UI uses Sign in with Plex/server selection rather than an existing-token paste field. The requested existing token is in the private note for reference.
- MQTT: skip for Web/HA testing; needed only for ESP32 panels.
- Sonos/Apple TV and existing HA weather/plants use the HA connection, not separate API keys.

## What can be tested

Fresh account creation, stored settings, connection tests/player discovery after manual credentials, display configuration and simulated artwork preview. Preview-only means HA/MQTT background workers are stopped; it is not a live-playback test. Clicking connection tests/discovery explicitly contacts those providers.

The new wizard, individual-player model, built-in city-search weather and HA companion are not implemented. Preview mode cannot validate those or live media behaviour. No new VM was provisioned and the production controller was not restarted.

## Running process

The loopback service was started in a managed terminal session with output redirected to .local/onboarding-test-20261009/server.log. Closing the browser does not stop it. A subsequent restart should preserve this test data rather than overwrite it; use a new data directory for another fresh-first-run scenario.

Verified before user interaction: auth/status reported setup required and unauthenticated, no admin existed, no provider tokens were stored, only Web displays existed and port 8081 listened only on 127.0.0.1.

Auth setup wording now refers to the server startup log instead of Docker logs so it matches the own-VM target.
