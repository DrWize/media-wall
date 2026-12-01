# Media Wall roadmap

This page tracks open work. See the [documentation index](docs/README.md) for setup and operations, the [implementation history](docs/implementation-history.md) for completed work, and the [verification log](docs/verification.md) for test evidence.

## GitHub releases and portable settings

- Windows viewer 0.2.2 uses a small installer that checks for the Microsoft .NET 10 Desktop Runtime. If it is missing, setup opens Microsoft's download page.

- Server 1.4.4 adds a Windows installer version picker, including verified earlier releases cached by the worker.

- Windows viewer 0.2.1 uses the existing Media Wall icon in the installer, app window and Windows shortcuts.
- Windows viewer 0.2.0 ships separately from server 1.4.3. The maintenance page offers the verified installer download alongside server updates. Windows 11 interactive upgrade and resize acceptance remain open.

- Version 1.4.2 adds a password-confirmed API connections export and a connection-only import preview.

- Added tag-driven native and Docker release assets, host-side discovery and GUI scheduling, and versioned settings and logo migration with optional API credentials.
- Local tests cover scheduling and settings round trips. Hosted private asset download, disposable native and Docker installation, and LXC 103 rollout remain open.

## API keys

Channel-logo automation uses a scoped bearer key created under **Home defaults → API keys**. Use loopback or an SSH tunnel, or configure a trusted HTTPS proxy over loopback with `MEDIA_WALL_API_KEYS_TLS_PROXY=1`. The proxy must overwrite `X-Forwarded-Proto` with the actual protocol.

## 1.3 roadmap

These priorities started in 1.3 and continue in 1.4. An open item may already have an implementation with acceptance work remaining. Docker is the primary development and distribution path. The existing .97 test guest runs native systemd on a VM. Fresh Proxmox LXC acceptance is still open.

### 1. Docker and native LXC application lifecycle

- [ ] Keep Docker primary for development, automated tests and distribution; use the same engine/setup UI for native Debian in unprivileged Proxmox LXC under systemd, without nested Docker.
- [ ] Support application installation, persistent settings/data, consistent backups, health verification and rollback in both deployment modes. Exclude Debian OS upgrades, Proxmox upgrades and host maintenance; check/document installation prerequisites only.
- [ ] Use tagged GitHub releases for production application updates; provide optional main/development tracking and read-only repository access while private. Do not overwrite an active native installation with git pull.
- [ ] LXC: prepare separate versioned application directories and Python environments, back up stopped data, switch the active release, restart systemd, verify health and support rollback with matching data. Helpers implemented and simulated-systemd recovery passed; real guest acceptance still required.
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

## Additional acceptance and follow-up

### Native deployment (historical VM evidence; LXC target)

- [ ] Provision a separately named unprivileged Debian 13 amd64 Proxmox LXC test guest with its own address/name/data; validate the native lifecycle defined in the 1.3 roadmap.
- [ ] Stage inherited systemd deployment in preview mode; verify first-run account, persistence, recovery and backup/restore.
- [ ] Configure fresh connections before live activation. Never default to existing production credentials/panel nodes.
- [ ] Accept Web-only operation first; desktop/panel paths follow independently. Prepare tested release bundles.

### Home Assistant companion

- [ ] Complete display-selection/editor, health and reauth UI acceptance. Reconfigure, outage/reconnect, revocation, restart persistence and unload passed in clean HA; graphical selection/reauth are implemented but browser-unverified.
- [ ] Complete clean-HA dashboard/browser acceptance and HACS release validation. Local runtime ZIP built under one custom_components/media_wall directory with canonical shared assets; no public metadata/license/publication acceptance yet.

### Artwork and TV4

- [ ] Future, only if needed: automatic logo lookup from a free source requiring no account.
- [ ] TV4 evidence: old HA SVG exists, returns HTTP 200 and renders independently; old card was blank and exact frontend cause remains unconfirmed. New engine reported Playback information (no artwork) and has no service-brand fallback.
- [ ] Reproduce fresh TV4 load/decode/candidate selection. Do not call it a missing logo file or assume dashboard replacement fixes it.
- [ ] Browser acceptance of JPG controls and viewer/card branding; actual TV4 state/load evidence remains separate. Existing HA SVG frontend blank cause is still unconfirmed.

### Bonuses after first media success

- [ ] Reusable weather places: built-in city search plus existing HA weather entity; independent display assignment.
- [ ] Open-Meteo adapter/attribution/shared cache, destination forecast timezone and independent display clock. Confirm provider terms before commercial distribution.
- [ ] Per-display HA plant selection, with room suggestions.
- [ ] Support weather-only/plant-only displays and per-display plant subsets.
- [ ] Defaults: 15-second media rotation, 10-second controls/info, 30-second bonus idle pages and automatic eligible-media return.

### Fresh-user release acceptance

- [ ] Fresh installation without copied household state, optional providers or MQTT.
- [ ] Several Sonos/Apple TVs, multiple rooms/displays, unavailable players, resumed setup, fresh identities on duplication and independent selection.
- [ ] Local media/remote weather, optional-provider failure, offline/recovery, migration and restart persistence.
- [ ] Decide licensing; retain third-party notices; clean versioned engine/companion releases and supported-version contract before HACS publication.
- [ ] Consider an HA app/add-on later. Own-VM hosting is the initial target.
