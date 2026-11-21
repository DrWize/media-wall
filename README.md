# Media Wall Platform

<img src="service/app_icons/icon-192.png" width="80" height="80" alt="Media Wall icon">

Media-first displays for browsers, tablets and optional Windows/ESP32 clients, powered by Home Assistant. The engine runs separately from Home Assistant, in Docker, with native Proxmox LXC deployment planned. Provider credentials and artwork matching stay on the backend.

Current source version: **1.4.0**. Docker images and native release bundles record their build timestamp in UTC. The admin footer displays it in Europe/Stockholm time with CET or CEST.

## Planned work

Application upgrade/recovery helpers now have isolated test coverage; other roadmap features remain pending. Docker remains primary for development, testing and distribution. Native Proxmox LXC under systemd is the eventual production target, pending installation/reboot/recovery acceptance. Debian OS updates and Proxmox maintenance are outside scope.

The [1.3 roadmap](TODO.md#13-roadmap) covers application updates and rollback, local linting and GitHub checks, a shared transparent-PNG logo library with separate TV4/TV4 Play/SVT/SVT Play identities, and private recently played media history with posters and album artwork. Current uploads are JPG-only and no media-history view is included yet.

## What is included

- English account creation and four permanent tabs: **Base setup**, **Connections**, **Homes & rooms**, and **Displays**. Advanced settings remain available.
- One Home Assistant connection, multiple organizational homes/rooms, guided player discovery and playback confirmation, and independent display assignments.
- Shared media rendering, optional TMDB/Plex enrichment and JPG channel/app logo fallback. Native artwork works without those optional providers.
- Optional Plants and Weather per display, including Home Assistant weather selection and an independent display clock timezone.
- Display-scoped access links, server-side credentials, session authentication, CSRF protection and access revocation.
- An initial Home Assistant companion and shared-renderer dashboard card. It is separate from the engine and is not yet published through HACS.

## Start with Docker

Install Git and Docker with Compose (Docker Desktop on Windows). Access to this private repository is required. Home Assistant is needed for live media; MQTT is only required for ESP32 targets. Node.js is used for development checks, not by the running service.

```sh
git clone https://github.com/DrWize/media-wall.git
cd media-wall
docker compose -f deploy/docker/compose.yaml up -d --build
```

Open **http://127.0.0.1:8084/login**, create an administrator account, and continue through Base setup → Connections → Homes & rooms → Displays. Add a screen using Name → Room → Media → Preview and create. No setup code or copied configuration is required.

This command starts **preview mode**: background Home Assistant/MQTT workers are stopped. Draft previews can still read configured providers on request. For an entirely isolated trial, use synthetic data and leave real connections empty.

After configuring your connections and reviewing the display targets, enable live operation:

```sh
docker compose -f deploy/docker/compose.yaml -f deploy/docker/compose.live.yaml up -d --build
```

On Windows, `./media-wall-start.ps1` starts preview mode for an unmanaged install; `./media-wall-start.ps1 -Live` enables live operation. After a managed upgrade, it retains the pinned image and current mode; use `-Preview` to explicitly return to preview. Running the base Compose configuration alone returns to preview and bypasses any lifecycle image pin.

The supplied configuration binds only to this computer at `127.0.0.1:8084`. Remote access needs a separately reviewed deployment/network configuration. See [Docker operation](docs/docker-preview.md) and [native VM installation](docs/vm-installation.md). For native guests, use the [scripted update workflow](docs/upgrades.md#scripted-native-updates).

## Displays and optional companion

Create browser/tablet displays from **Displays**, then open their display-scoped links. The Windows viewer and ESP32 assets are optional; see the [desktop guide](desktop/README.md) and [architecture](docs/architecture.md). Built Windows installers are not committed: the authenticated download is available only when an installer has been built and included in the image.

The [Home Assistant companion guide](integrations/home_assistant/README.md) explains how to build its runtime package and pair a display. The package includes generated shared assets; copying the source directory alone is insufficient. HACS will distribute the companion, not the engine. Companion browser/editor acceptance and HACS publication remain pending.

## Data, backups and updates

The admin **Updates & recovery** screen offers one-click installation of prepared updates, complete backups and recovery from a selected backup. A separate host worker keeps operations running through application restarts. Follow the [one-time host setup](docs/upgrades.md#one-click-admin-maintenance) for Docker or native LXC; existing installations need this bootstrap before the GUI controls become available.

Docker stores accounts, sessions, settings and cached data in `.local/docker-preview/data`, mounted at `/data`. Keep this directory private. Container recreation retains it.

Follow the [application upgrade and recovery guide](docs/upgrades.md) for staged upgrades, HTTP health checks and rollback with matching data. Build a distinct reviewed image first; the helper backs up stopped data and restores the previous image/data on failed activation. Routine start/stop helpers retain the pinned image after a managed upgrade.

For an independent manual backup, stop this project's container and make a private copy of that entire directory:

```sh
docker compose -f deploy/docker/compose.yaml stop preview
```

After copying stopped data to a private backup location outside Git, restart with the same deployment configuration and mode. Restore data only while stopped. Never commit backups, credentials, sessions or runtime state. This repository does not provide an upgrade procedure for the retired `docker/compose.yml` installation.

## Development and verification

Create a project-local Python 3.14 environment and install dependencies:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-service.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
Get-ChildItem tests -Filter 'test_*.js' | ForEach-Object { node $_.FullName; if ($LASTEXITCODE) { throw "Failed: $($_.Name)" } }
```

Optional legacy Home Assistant-reference tests require an explicitly configured `MEDIA_WALL_TEST_HA_ROOT`. Normal checks use isolated fixtures and must not depend on production services.

See [verification evidence](docs/verification.md), [the roadmap](TODO.md), [onboarding](docs/onboarding.md) and [reuse provenance](docs/reuse.md). Automated checks, prior browser evidence and physical-device acceptance are recorded separately. Native VM/systemd and remaining companion UI acceptance are not claimed complete.

For a native LXC/VM installation with a forgotten administrator password, run `sudo media-wall-reset-admin` from its console or over SSH, then create a new account at `/login`. The reset retains connections, displays and media settings.

## Repository and attribution

This repository contains Media Wall Platform 1.4.0. The 1.2.0 source replacement retained the earlier Git history. It reuses the original engine and renderer; provenance is recorded in [the reuse manifest](docs/reuse-manifest.json). Retain bundled third-party licenses and attribution. A project-wide license decision and public/HACS distribution remain future work.
