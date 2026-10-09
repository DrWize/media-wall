# Media Wall Platform

A separate project for a media-first display service on its own Debian VM, with a companion Home Assistant integration.

Created 2026-10-09 from the current `esp32-nowplaying` working tree. Reusable service/viewer code, tests, native deployment scripts and optional desktop/panel source are included. No production credentials, settings, runtime data, Git history or remote were imported. See [reuse provenance](docs/reuse.md).

## Current status

The inherited Python engine, authenticated Admin, Web viewers, provider enrichment and optional Plants/Weather/native panel modules are real source code. The existing Admin remains the development interface. **The new guided onboarding and Home Assistant companion are specified, not implemented.** This project is not deployed to its VM or connected to production devices. An isolated local [first-run test instance](docs/manual-testing.md) is available for account and connection testing.

## Product direction

- Media first: connect HA, choose players, improve artwork, add a display, preview and start.
- Setup and onboarding are English only; no setup-language selector.
- TMDB and Plex enrich media; native artwork remains usable without either.
- Weather and Plants are optional bonuses offered after the first media display works.
- Homes and rooms organize independently selectable players and displays. Initially connect one HA server.
- Suggest a display's room players, then allow explicit customization.
- Weather places are independent of homes/rooms; display clock timezone is independent of forecast timezone.
- The engine runs on its own VM. The HA companion supplies setup/access and a shared-renderer dashboard card; it does not host the engine.

Read [architecture](docs/architecture.md), [onboarding](docs/onboarding.md), [text mockup](docs/onboarding-mockup.txt), [VM installation](docs/vm-installation.md), [HA workstream](integrations/home_assistant/README.md), [verification](docs/verification.md) and the ordered [TODO](TODO.md).

## Local verification

Create a new environment rather than copying another project's environment:

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-service.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
Get-ChildItem tests -Filter 'test_*.js' | ForEach-Object { node $_.FullName; if ($LASTEXITCODE) { throw "Failed: $($_.Name)" } }
```

Optional legacy HA-reference tests require explicitly configured `MEDIA_WALL_TEST_HA_ROOT`. Node is for validation, not service runtime.

## Isolated preview

```powershell
.\.venv\Scripts\python.exe -m service.app --config config/vm-web.example.yaml --data .local/preview --preview-only --web-host 127.0.0.1 --web-port 8081
```

Open `http://127.0.0.1:8081/admin` and use the one-time setup code printed privately. Preview never starts HA/MQTT workers. New onboarding/integration acceptance remains on the TODO.

## Publication

Local Git repository with no remote. Public/HACS publication and a project license decision are future work. Retain bundled third-party licenses and attribution. HACS will install the HA companion, not the VM service.
