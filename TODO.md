# Media Wall Platform TODO

Created 2026-10-09. The original production project has its own independent roadmap.

## Current work - 2026-11-17

- Room-centred device and media-wall presentation (2026-11-17): Homes & rooms now groups editable room cards by home, shows recognizable device-family chips, media walls in each room and a deliberate Unassigned section. Manufacturer/model hints from Home Assistant are retained for recognition and search, duplicate friendly names are warned, and technical entity IDs moved behind Device details. Displays now shows all media walls grouped by physical home/room, including multiple walls per room, explicit-player/follow-room status and selected player chips; Add media wall from a room preselects that location without changing player selection rules. Add room immediately opens that room's player manager and focuses its editable name instead of silently adding a card. Room/home creation and inline screen-room creation use LAN-safe fallback IDs when `crypto.randomUUID` is unavailable on a plain-HTTP address. All 285 Python tests (two intentional skips) and all 19 JavaScript suites pass. Browser visual acceptance remains user-owned.

- Legacy onboarding/screen-step repair (2026-11-17): preserve completed setup when recreating an administrator on a configured legacy install, recover incomplete saved onboarding when an existing display has no active draft, normalize inherited empty/unknown playback types to generic media, and render screen-step movement immediately so visible/internal steps cannot diverge. Exact `.97` diagnosis: pre-upgrade settings had one display and no onboarding; password recreation produced incomplete onboarding, its Plex player had an empty type, the first save failed, and the second click emitted the misleading room error while Step 1 remained visible. Verification: 285 Python tests (two intentional skips), all 19 JavaScript suites, Compose validation, empty-room Step 2/create-room UI and focused migration regressions passed. Named LXC activated release 1.3.0-58a6f99 after checksum-verified backup and exact private-copy migration; live API reports onboarding complete, account/connections/display/media match the backup, display-scoped access works, three players normalize, ownership is correct and systemd is active with zero restarts. Browser refresh/visual acceptance remains user-owned.

- Native SSH administrator reset (2026-11-17): added `sudo media-wall-reset-admin` for native LXC/VM installations. Activation installs the root-only command; it stops/starts the service as root but runs the existing `--reset-admin` path as the `media-wall` service user, retaining configuration and correct data ownership. Disposable native-helper regression passed both service states, exact CLI arguments and service-user execution; all 25 focused admin tests passed. On the named 192.168.1.97 LXC, the committed helper passed shell parsing, exact install/readback, non-root refusal and unchanged 1.3.0 service health. The reset action was not invoked during deployment. Documentation covers account recreation at `/login`.

- Native guest application upgrade (2026-11-17): user-authorized target 192.168.1.97 activated 1.3.0-6103f83 from GitHub commit 6103f83b9901065c38096909fe13d3c9ddb822d7. On-guest checks: 283 Python tests with two intentional skips in a private network namespace, all 19 JavaScript suites, settings-copy migration and post-activation preservation of account/connections/displays/media passed. Existing systemd unit retained byte-for-byte; service active with zero automatic restarts; external API confirms 1.3.0 and completed setup. Full backup: /root/media-wall-backups/pre-1.3.0-20261117T182522Z.tar.gz; immediate pre-activation data: /root/media-wall-stage-1.3.0/activation-data.tar.gz. Previous release plants-recovery-20261009 retained. No Debian/Proxmox maintenance performed. Reboot, rollback execution and physical/browser acceptance remain untested; this does not complete general LXC acceptance.

- 1.3.0 roadmap/version update: documented Docker/native-LXC lifecycle, local/GitHub checks, shared logos and private media history as pending. Version/tag consistency, documentation links, manifest JSON and Compose validation passed. All 25 isolated admin tests passed, including footer metadata. Local live Docker rebuilt and verified healthy at version 1.3.0, Built 2026-11-17, with existing setup retained; stopped-data backup at .local/backups/pre-1.3.0-20261117-183620/data. Companion version remains independent. No remote deployment, release tag or image publication.

- GitHub source replacement 1.2.0 (2026-11-17): new local source replaces the old main tree with ordinary Git history retained. README rewritten for current Docker/account/setup/live workflow; obsolete GitHub-only deployment/docs removed. Source audit excludes private/generated data. Replacement-image verification: 283 Python tests (two intentional HA-reference skips), all 19 JavaScript suites, Compose validation, documentation links and fresh isolated Docker account/setup/footer smoke passed. No existing local or remote runtime deployment. Full evidence: docs/verification.md.

- Local Docker release 1.2.0 (2026-11-17): version and Compose image tag updated; existing immutable build-date generation and admin footer reused. All 25 tests.test_admin checks passed in the isolated new image, including footer metadata. Local live container on 127.0.0.1:8084 recreated and healthy; API reports 1.2.0, image metadata reports Built 2026-11-17, existing setup retained. Stopped-data backup: .local/backups/pre-1.2.0-20261117-160941/data. No remote deployment or browser/hardware acceptance performed.

- Sections 0 and 1 rechecked: 320 imported paths present, private-file/pattern audit clear, dependencies consistent, 243 Python tests (two intentional skips), all 13 JS suites and isolated Chrome four-tab acceptance passed. See docs/verification.md.
- Section 2: user authorized local Docker as the isolated Linux test target. Fresh preview runs at http://127.0.0.1:8084/login with separate data; 248 Python tests passed on Debian 13. Source release and container acceptance are recorded below; native VM/systemd acceptance still needs a separately named target. Keep later sections in roadmap order.
- Continued sections 2 Ã¢â€ â€™ 3 Ã¢â€ â€™ 4 using local isolated tests (user choice): native helper recovery regressions, first companion milestone against clean HA 2026.10.1 and JPG logo fallback implemented. Native VM/systemd and actual browser acceptance remain open. Next: browser acceptance of HA card/editor and JPG setup/viewer, reauth/health acceptance and fresh synthetic release checks before section 5 bonuses. No connected browser was available in the tool inventory during this turn.

## 1.3 roadmap

Version 1.3.0 is a roadmap/version update. Every unchecked item below is planned, not implemented or accepted. This roadmap supersedes earlier VM-only direction; historical evidence remains below.

### 1. Docker and native LXC application lifecycle

- [ ] Keep Docker primary for development, automated tests and distribution; use the same engine/setup UI for native Debian in unprivileged Proxmox LXC under systemd, without nested Docker.
- [ ] Support application installation, persistent settings/data, consistent backups, health verification and rollback in both deployment modes. Exclude Debian OS upgrades, Proxmox upgrades and host maintenance; check/document installation prerequisites only.
- [ ] Use tagged GitHub releases for production application updates; provide optional main/development tracking and read-only repository access while private. Do not overwrite an active native installation with git pull.
- [ ] Docker: prepare a versioned image, back up stopped data, recreate with the same storage/mode, verify health, and restore the previous image plus matching backup on failed activation.
- [ ] LXC: prepare separate versioned application directories and Python environments, back up stopped data, switch the active release, restart systemd, verify health and support rollback with matching data.
- [ ] Validate LXC fresh install, permissions, service/reboot persistence, updates, failed activation and backup restoration on a separately named test guest before claiming LXC support.

### 2. Local checks and GitHub validation

- [ ] Introduce correctness-focused Ruff, ESLint, ShellCheck and Compose validation; fix the baseline without a broad unrelated formatting rewrite.
- [ ] Run local Python/JavaScript tests, Docker builds, fixture smoke checks, secret/dependency scans and logo validation; keep generated output ignored.
- [ ] Add GitHub checks for committed-source lint, tests, secret checks and a Docker build. Local Docker script checks do not replace real LXC acceptance.

### 3. Shared logo library

- [ ] Prefer static transparent PNG (8-bit RGBA/sRGB), retain JPG compatibility, preserve partial alpha edges and strip unnecessary metadata. Validate actual image format, upload size and decoded dimensions; reject empty/fully transparent images. Retain the 2 MB upload limit; recommend 512-1024 px longest side.
- [ ] Preserve aspect ratio and render consistent margins, with a preview on the actual dark background; composite transparency only for final output. Defer SVG/animation uploads.
- [ ] Separate TV4, TV4 Play, SVT and SVT Play identities and logos. Remove current TV4/TV4 Play grouping; use exact app/channel identifiers and aliases only within the same service.
- [ ] Keep programme/native artwork first, then local logo overrides, then approved shared logos. Share matching/fallback logic in the backend.
- [ ] Provide explicit reviewed GitHub contributions; never publish private uploads automatically. Track source, attribution and redistribution information.
- [ ] Before implementation, decide shared-library hosting/private access and distribution/refresh behavior. Bundle approved logos with builds initially unless a later design changes this.

### 4. Recently played media and images

- [ ] Design a private recently played view for movies, shows and music with posters/album artwork, playback time and source, including responsive browsing and missing-artwork states.
- [ ] Group repeated provider state updates into meaningful playback entries; define event detection, deduplication and episode/track grouping before implementation.
- [ ] Define persistent storage, retention/count limits, image cache limits, clear-history controls and access boundaries before implementation. Never publish household playback history or cached artwork to GitHub.
- [ ] Validate mixed media, repeated updates, source changes, missing images, restart persistence, retention/clear behavior and responsive UI with synthetic fixtures.

## 0. Independent baseline

- [x] Copy reusable working-tree source/tests/deployment with per-file hash provenance, including selected uncommitted fixes.
- [x] Exclude credentials, production configuration/runtime, Git history and compiled outputs.
- [x] Record VM + HA architecture and English-only media-first onboarding.
- [x] Verify from a new project-local environment: 217 Python tests run (two explicit HA-reference skips), all 12 JS suites and isolated preview smoke. See docs/verification.md.
- [x] Started loopback-only first-run test on 2026-10-09 at http://127.0.0.1:8081 with fresh Web-only data, preview-only workers and no imported keys. See docs/manual-testing.md. Superseded by the new code-free wizard test; original test data retained.

## 1. First increment: fresh setup

- [x] Cleaner shared admin footer (2026-10-13): three aligned areas for brand/author/year, Version/Built metadata without quotes and GitHub icon/link; shared CSS, narrow stacking and hover/focus styling. File inspection and focused footer regression passed; local Docker live rebuild verified. Visual acceptance left to user; no GUI or screenshots.

- [x] Admin footer author/year/version/build date (2026-10-13): DrWize, current Stockholm year, service version and immutable Docker build date. Both local Docker pages browser-verified; focused template/date regression passed.

- [x] Admin GitHub footer (2026-10-13): setup and Advanced settings link to https://github.com/DrWize/media-wall; scoped styles, safe new-tab attributes and focus indicator. Both deployed hrefs and Advanced settings visual placement verified on local Docker 8084.

- [x] Replace Video/Music selection UI with one player list and guided Home Assistant playback confirmation (2026-10-12): explicit per-player confirmation, sequential TV/music addition, manual/offline fallback, retry and legacy selection preservation. 57 focused Python checks and all 17 JS suites passed; isolated Chrome and local Docker rollout evidence is recorded in docs/verification.md. User movie/physical acceptance remains separate.

- [x] Record the initial room-first Displays text proposal in docs/room-first-display-mockup.txt (2026-10-11). Superseded for screen creation by the approved 2026-10-12 screen-first design below.
- [x] Save the approved Name -> Room -> Media -> Preview and create text design in docs/add-screen-mockup.txt (2026-10-12): multiple Video/Music players, shared HA playback scan with active players first across rooms, manual selection and compatibility/review scenarios. Verified manifest JSON/path references, 12 local Markdown links, four mockup steps and whitespace across six changed documents; scoped git diff --check passed. Design only; no runtime/browser/hardware acceptance claimed.
- [x] Implement the approved add-screen UI in docs/add-screen-mockup.txt (2026-10-12): Name/Room/Media/Preview, inline room creation, explicit multiple Video/Music selections, shared read-only HA playback identification, shared-renderer preview and existing-display preservation. Isolated regression and Chrome synthetic-HA creation/edit/reload/cancel/preview acceptance passed; evidence in docs/verification.md. Hardware and production acceptance remain separate.
- [x] Refine the media picker into Active with stream Ã¢â€ â€™ Active Ã¢â€ â€™ Inactive groups across all rooms (2026-10-12), keeping inactive sources last and showing counts. Search/refresh preserve the grouping; old idle/off metadata does not imply a stream. All 16 JS suites and isolated Chrome grouping/search/refresh acceptance passed; see docs/verification.md.
- [x] Replace wizard-only navigation with four permanent system tabs: Base setup, Connections, Homes & rooms and Displays; preserve existing progress and allow later configuration without creating duplicate displays. Rechecked 2026-10-11 with regression/API coverage and isolated Chrome navigation, apply, edit and service-restart persistence; display ID/access link/player assignments preserved. See docs/verification.md.
- [x] Allow empty first-run configuration without fake sources/panels; validate activation separately and preserve migrated settings.
- [x] Add code-free account creation and resumable English-only Connect Ã¢â€ â€™ Organize Ã¢â€ â€™ Displays wizard, optional TMDB/Plex/MQTT and live/sample preview.
- [x] Wizard activates individually selectable players, retaining legacy preferences/assignments and explicit TV-audio associations. Legacy Admin source editor remains available.
- [x] Default wizard displays to explicit enabled room-player selections; offer opt-in follow-room and independent selection/Auto.
- [x] Configure home/display-clock/forecast timezones; require MQTT only for ESP32.
- [x] Persist an installation-specific MQTT client identity; use unique identities for connection tests.

- [x] Verify wizard with 234-test Python regression, final 47 focused checks, all 12 JS suites and Chrome synthetic-HA flow. See docs/verification.md.
- [x] Open fresh local test at http://127.0.0.1:8081/login using .local/onboarding-wizard/data; retain original test runtime.

## 2. Native deployment (historical VM evidence; LXC target)

- [x] User-authorized local Docker live playback test (2026-10-13): backed up private local data while stopped, activated loopback 8084 with opt-in live Compose override, verified current movie/poster decode and actual HA weather dropdown in Chrome. Web-only targets; no production changes or hardware acceptance. Use media-wall-start.ps1 -Live to retain live mode on rebuild. See docs/docker-preview.md and docs/verification.md.

- [x] Prepare versioned source bundles with Linux text normalization, per-file hashes and archive checksum; verify the extracted source with 248 Python tests (two intentional skips), 13 JS suites and fresh CLI account/security/persistence smoke. See docs/verification.md.
- [x] Use the authorized local Docker installation for isolated Debian 13 preview acceptance: fresh account, four tabs, empty connections, persistent sessions/settings/setup/MQTT identity, revocation, settings backup and stopped-runtime backup/restore. Dedicated Compose project and loopback port 8084; no production access. See docs/docker-preview.md and docs/verification.md.
- [x] Exercise native backup/restore/activation/rollback in disposable Linux filesystems with simulated systemctl: private archives, stopped/running state, checksum/path rejection before service stop and preview-mode rollback. This is helper regression evidence, not native VM/systemd acceptance.
- [ ] Provision a separately named unprivileged Debian 13 amd64 Proxmox LXC test guest with its own address/name/data; validate the native lifecycle defined in the 1.3 roadmap.
- [ ] Stage inherited systemd deployment in preview mode; verify first-run account, persistence, recovery and backup/restore.
- [ ] Configure fresh connections before live activation. Never default to existing production credentials/panel nodes.
- [ ] Accept Web-only operation first; desktop/panel paths follow independently. Prepare tested release bundles.

## 3. Home Assistant companion

- [x] UI config flow for engine connection/version validation and display-scoped pairing; clean HA 2026.10.1 config/duplicate acceptance passed. Admin/provider credentials stay out of cards.
- [x] HA-authenticated media state/artwork bridge and card using extracted shared renderer; real HA API/PNG acceptance and independent-root renderer regressions passed. Browser/card visual acceptance remains below.
- [x] Resolve frame/cross-site-cookie incompatibility through the HA WebSocket bridge; existing Admin frame/cookie security retained.
- [ ] Complete display-selection/editor, health and reauth UI acceptance. Reconfigure, outage/reconnect, revocation, restart persistence and unload passed in clean HA; graphical selection/reauth are implemented but browser-unverified.
- [ ] Complete clean-HA dashboard/browser acceptance and HACS release validation. Local runtime ZIP built under one custom_components/media_wall directory with canonical shared assets; no public metadata/license/publication acceptance yet.

## 4. Artwork and TV4

- [x] Optional channel/app JPG upload in Connections: TV4 / TV4 Play slot requires only a JPG, without renaming/URLs. Reuse across displays after programme/native artwork fails, before playback information. Persistent private files, replace/remove and unrelated-settings preservation tested.
- [ ] Future, only if needed: automatic logo lookup from a free source requiring no account.
- [ ] TV4 evidence: old HA SVG exists, returns HTTP 200 and renders independently; old card was blank and exact frontend cause remains unconfirmed. New engine reported Playback information (no artwork) and has no service-brand fallback.
- [ ] Reproduce fresh TV4 load/decode/candidate selection. Do not call it a missing logo file or assume dashboard replacement fixes it.
- [x] Synthetic regression for exact brand/channel matching, unknown-app/title isolation, JPG validation/persistence and failed native decode Ã¢â€ â€™ logo Ã¢â€ â€™ programme-art recovery. TV4 service-only titles skip TMDB search.
- [ ] Browser acceptance of JPG controls and viewer/card branding; actual TV4 state/load evidence remains separate. Existing HA SVG frontend blank cause is still unconfirmed.

## 5. Bonuses after first media success

- [x] Per-screen extras lifecycle and desktop download (2026-10-13): shared Add/Enable/Disable/Remove controls in Displays and Advanced settings; optional plants_enabled/weather_enabled flags preserve disabled assignments, legacy defaults, media/link identity and other screens. One activation helper gates workers, navigation/idle and display APIs. Windows self-contained installer built/self-tested, exact Docker exception added, authenticated availability/download verified with matching SHA-256. 283 Python checks (two intentional skips), 19 JS suites and focused onboarding/lifecycle checks passed; no GUI, installation or physical acceptance. Local Docker live deployment on 8084; see docs/verification.md.


- [x] Agreed web weather layout (2026-10-13): location/date upper left, clock centered, current conditions upper right, five details down left; humidity only in its box. Container breakpoint at 700px uses stacked forecasts and three-plus-two boxes. Weather/shared-renderer JS and 19 Python idle checks passed; isolated responsive and local Docker live browser acceptance recorded in docs/verification.md. Physical renderer unchanged.

- [x] Advanced settings HA weather dropdown (2026-10-13): authenticated discovery, names/entity IDs, unavailable and saved/missing entries, None, refresh/empty/error states; corrected screen-save payload to omit read-only metadata. 40 focused Python checks, JS picker checks and isolated Chrome save/reload acceptance passed. Local 8084 preview updated; runtime stays preview-only. See docs/verification.md.

- [ ] Reusable weather places: built-in city search plus existing HA weather entity; independent display assignment.
- [ ] Open-Meteo adapter/attribution/shared cache, destination forecast timezone and independent display clock. Confirm provider terms before commercial distribution.
- [ ] Per-display HA plant selection, with room suggestions.
- [x] Offer existing HA Weather/Plants after media success.
- [ ] Support weather-only/plant-only displays and per-display plant subsets.
- [ ] Defaults: 15-second media rotation, 10-second controls/info, 30-second bonus idle pages and automatic eligible-media return.

## 6. Fresh-user release acceptance

- [ ] Fresh installation without copied household state, optional providers or MQTT.
- [ ] Several Sonos/Apple TVs, multiple rooms/displays, unavailable players, resumed setup, fresh identities on duplication and independent selection.
- [ ] Local media/remote weather, optional-provider failure, offline/recovery, migration and restart persistence.
- [ ] Decide licensing; retain third-party notices; clean versioned engine/companion releases and supported-version contract before HACS publication.
- [ ] Consider an HA app/add-on later. Own-VM hosting is the initial target.
