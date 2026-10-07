# Media Wall

A full-screen media, Plants and weather display for ESP32 openHASP panels, Web browsers, iPad and the Windows display widget. Home Assistant supplies media and weather; Docker keeps credentials and cached data server-side.

## Install the service

You need access to this private repository, Git, Docker with Compose, Home Assistant and an MQTT broker for ESP32 panels.

```powershell
git clone https://github.com/DrWize/media-wall.git
cd media-wall
Copy-Item config/display-service.example.yaml config/display-service.yaml
Copy-Item docker/.env.example docker/.env
```

Fill in your own Home Assistant/MQTT values in `docker/.env`. Set media entities and panel URL/node in `config/display-service.yaml`. Use your panel's reachable IP or saved local DNS name; the example hostname is a placeholder.

```powershell
docker compose -f docker/compose.yml --env-file docker/.env up -d --build display-service
```

Open `http://localhost:8080/admin`. On first startup, get the one-time setup code from the service logs and create your administrator account:

```powershell
docker compose -f docker/compose.yml --env-file docker/.env logs display-service
```

After initial import, Admin's persistent settings are authoritative. Do not replace existing settings with examples during an upgrade. The `docker_display-cache` volume contains credentials, settings and cached assets; keep backups local.

## Use a display

Add or edit a screen in Admin, assign its media sources and use **Open in browser** or **Open display window**. A display link authorizes that screen without granting Admin access. On iPad, open the saved display in Safari and use **Add to Home Screen** for its app icon and full-screen view.

Click or tap to reveal the left menu. **Media**, **Plants** and **Weather** appear according to the saved display configuration. **Next source** and **Auto** affect only that viewer. Controls disappear after ten seconds by default; background updates keep them hidden.

Enable **Watercan** in Admin to show Plants. Set **Idle weather entity** and **Weather location name** for Weather. The existing installation uses the HA/Met.no home forecast labelled **Solna**. Without eligible media, Plants and Weather alternate every thirty seconds when both are enabled; Weather alone remains visible. Media returns when playback becomes eligible again.

Read the [menu guide](docs/display-menu.md), [weather guide](docs/idle-weather.md) and [Windows widget guide](desktop/README.md) for controls and platform differences.

## Develop and test

Use Python 3.12 and Node.js for the checks:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-service.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
Get-ChildItem tests -Filter 'test_*.js' | ForEach-Object { node $_.FullName; if ($LASTEXITCODE) { throw "Failed: $($_.Name)" } }
docker compose -f docker/compose.yml --env-file docker/.env config --quiet
```

For an isolated preview without panel commands:

```powershell
.\.venv\Scripts\python.exe -m service.app --config config/display-service.example.yaml --preview-only --web-port 8081
```

Simulation provides sample music, movie and TV artwork. Admin preview defaults to Live; choose Simulation in its sidebar when using a preview-only instance.

## Windows and ESP32 builds

The Windows widget requires the .NET 10 SDK and WebView2. Run `scripts/Build-Desktop.ps1`; the build creates the installer locally. Build outputs are excluded from Git. See [desktop/README.md](desktop/README.md).

ESP32 firmware overlays and the pinned upstream revision are included. See [firmware build instructions](docs/firmware-build.md). Menu and weather updates use native objects and SD assets and require no firmware change. Native object creation and visibility commands use batches of at most four entries.

## Operations and project status

- [Operations](docs/operations.md): installation, backups, upgrades and recovery.
- [Administrator API](docs/admin-api.md): authenticated inspection and settings.
- [Timing](docs/timing.md): what browser, broker and render measurements prove.
- [TODO](TODO.md): implementation evidence and remaining physical acceptance.

Credentials, private configurations, runtime data, captures, virtual environments and compiled packages stay local even though this GitHub repository is private. Weather icons retain their [amCharts attribution and license](service/weather_icons/LICENSE.txt). The app icon's master, generation prompt and export instructions are in [service/app_icons](service/app_icons/README.md).
