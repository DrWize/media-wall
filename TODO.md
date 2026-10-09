# Media Wall Platform TODO

Created 2026-10-09. The original production project has its own independent roadmap.

## 0. Independent baseline

- [x] Copy reusable working-tree source/tests/deployment with per-file hash provenance, including selected uncommitted fixes.
- [x] Exclude credentials, production configuration/runtime, Git history and compiled outputs.
- [x] Record VM + HA architecture and English-only media-first onboarding.
- [x] Verify from a new project-local environment: 217 Python tests run (two explicit HA-reference skips), all 12 JS suites and isolated preview smoke. See docs/verification.md.
- [x] Started loopback-only first-run test on 2026-10-09 at http://127.0.0.1:8081 with fresh Web-only data, preview-only workers and no imported keys. See docs/manual-testing.md. Guided wizard remains unimplemented.

## 1. First increment: fresh setup

- [ ] Allow empty first-run configuration without fake sources/panels; validate activation separately and preserve migrated settings.
- [ ] Add resumable English-only flow: server/HA, players/rooms, TV-audio associations, optional TMDB/Plex, media display, preview/start.
- [ ] Replace restrictive music/video source pairs with individually selectable players; migrate identities/assignments and preserve TV-audio deduplication.
- [ ] Default displays to explicit enabled room-player selections; offer opt-in follow-room and independent selection/Auto.
- [ ] Configure timezone and MQTT client identity; require MQTT only for ESP32.

## 2. Own VM

- [ ] Provision a new Debian 13 amd64 VM with its own address/name/data. No VM ID/IP is currently assigned.
- [ ] Stage inherited systemd deployment in preview mode; verify first-run account, persistence, recovery and backup/restore.
- [ ] Configure fresh connections before live activation. Never default to existing production credentials/panel nodes.
- [ ] Accept Web-only operation first; desktop/panel paths follow independently. Prepare tested release bundles.

## 3. Home Assistant companion

- [ ] UI config flow for VM connection/version validation and display-scoped pairing; keep admin credentials out of cards.
- [ ] HA-authenticated state/artwork access and a card using the extracted shared renderer.
- [ ] Resolve frame/cross-site-cookie incompatibility through the bridge; preserve Admin security rather than use an unsecured iframe.
- [ ] Reconfigure, display selection, health, reconnect, revocation and unload.
- [ ] Clean-HA acceptance and HACS runtime packaging under one custom_components/media_wall directory. Publication is separate.

## 4. Artwork and TV4

- [ ] Engine brand fallbacks after usable programme/native artwork and before playback information.
- [ ] TV4 evidence: old HA SVG exists, returns HTTP 200 and renders independently; old card was blank and exact frontend cause remains unconfirmed. New engine reported Playback information (no artwork) and has no service-brand fallback.
- [ ] Reproduce fresh TV4 load/decode/candidate selection. Do not call it a missing logo file or assume dashboard replacement fixes it.
- [ ] Verify correct branding, no stale/unknown-app artwork, conservative TMDB identity and programme-art recovery.

## 5. Bonuses after first media success

- [ ] Reusable weather places: built-in city search plus existing HA weather entity; independent display assignment.
- [ ] Open-Meteo adapter/attribution/shared cache, destination forecast timezone and independent display clock. Confirm provider terms before commercial distribution.
- [ ] Per-display HA plant selection, with room suggestions.
- [ ] Weather/Plants offered after media success; weather-only/plant-only displays supported as explicit choices.
- [ ] Defaults: 15-second media rotation, 10-second controls/info, 30-second bonus idle pages and automatic eligible-media return.

## 6. Fresh-user release acceptance

- [ ] Fresh installation without copied household state, optional providers or MQTT.
- [ ] Several Sonos/Apple TVs, multiple rooms/displays, unavailable players, resumed setup, fresh identities on duplication and independent selection.
- [ ] Local media/remote weather, optional-provider failure, offline/recovery, migration and restart persistence.
- [ ] Decide licensing; retain third-party notices; clean versioned engine/companion releases and supported-version contract before HACS publication.
- [ ] Consider an HA app/add-on later. Own-VM hosting is the initial target.
