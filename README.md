# Media Wall Platform

<img src="service/app_icons/icon-192.png" width="80" height="80" alt="Media Wall icon">

Media Wall shows what is playing on Home Assistant devices. It supports browsers and tablets, with optional Windows and ESP32 viewers. The engine runs separately from Home Assistant and keeps provider credentials and artwork matching on the server.

**Source version 1.4.9.** The admin footer displays the release build timestamp in Stockholm time.

## Quick start

Install Git and Docker with Compose.

~~~sh
git clone https://github.com/DrWize/media-wall.git
cd media-wall
docker compose -f deploy/docker/compose.yaml up -d --build
~~~

Open <http://127.0.0.1:8084/login> and create an administrator account. Follow **Home defaults → Connections → Homes & rooms → Displays** to connect Home Assistant and create your first display.

The default Compose project binds to loopback and starts in preview mode with the background Home Assistant and MQTT workers stopped. Use the [Docker guide](docs/docker-preview.md) to enable live media or operate a managed installation. The [Debian systemd guide](docs/vm-installation.md) covers the native path. Fresh Proxmox LXC acceptance is pending.

## What you can do

- Organize one Home Assistant connection into homes and rooms, then assign players independently to each display.
- Open displays with scoped access links. Preview live media or simulated content from **Media preview**.
- Use optional TMDB and Plex artwork enrichment, [transparent PNG or JPG channel logos](docs/onboarding.md#channel-and-app-logos), and per-display Weather and Plants.
- Enable private playback history for movies, episodes, and music under **Media preview → Recently played**. See the [history and privacy guide](docs/recently-played.md).
- Use **Maintenance → Backups & updates** for prepared updates, full backups and restore after [installing the host worker](docs/upgrades.md#one-click-admin-maintenance).

## Documentation

| Need | Guide |
| --- | --- |
| First setup and page locations | [Onboarding](docs/onboarding.md) · [Menu map](docs/navigation-priorities.md) |
| Run or deploy the engine | [Docker](docs/docker-preview.md) · [Native Debian](docs/vm-installation.md) |
| Update, back up or recover | [Upgrades and recovery](docs/upgrades.md) |
| Choose an update source | [GitHub release checks](docs/upgrades.md#github-release-checks) |
| Contribute a channel or app logo | [Shared logo review](docs/shared-logos.md) |
| Set up an optional viewer | [Windows viewer](desktop/README.md) · [Home Assistant companion](integrations/home_assistant/README.md) |
| Develop or check release readiness | [Local and GitHub source checks](docs/README.md#develop-and-verify) · [Roadmap](TODO.md) |

## Attribution

Media Wall reuses the original engine and renderer. See the [reuse manifest](docs/reuse-manifest.json) for provenance and retain the bundled third-party notices. Project-wide licensing and HACS publication remain open.
