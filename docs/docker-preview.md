# Local Docker preview

Docker is the primary development, testing and distribution option. Native Proxmox LXC is the eventual production target; it uses the same engine directly under systemd. Application update/backup/rollback helpers are described in the [upgrade guide](upgrades.md); remaining acceptance is tracked in the [1.3 roadmap](../TODO.md#13-roadmap). Debian and Proxmox OS updates are outside scope.

Docker Desktop serves as the isolated Linux development/test target. It uses the same engine and renderer as the native deployment helpers. Native LXC acceptance and remaining HA companion acceptance are separate roadmap work.

The commands below describe initial/unmanaged operation. After a managed upgrade, use the start/stop helpers or the private `active.json` configuration described in the [upgrade guide](upgrades.md), so routine starts retain the selected image and mode.

From this project's directory in PowerShell:

```powershell
docker compose -f deploy/docker/compose.yaml up -d --build
docker compose -f deploy/docker/compose.yaml ps
```

Open <http://127.0.0.1:8084/login> and create your own account. The first run has no players, displays or provider credentials. The English setup uses Base setup → Connections → Homes & rooms → Displays.

The dedicated Compose project is `media-wall-platform-preview`. It binds only to this computer's loopback address and stores private runtime data in ignored `.local/docker-preview/data`. The process runs without root privileges, with a read-only image, a writable data directory and a temporary `/tmp`. The Debian 13/Python base image is pinned by digest; Python dependencies use the native release's hash-locked requirements.

This target starts in preview mode: background HA/MQTT workers stay stopped. Configured draft previews can read providers on request. Use synthetic connections for repository acceptance. Connecting a live HA or deploying an active media engine requires a separately named target; it is outside this local test.

On 2026-10-13, the user explicitly authorized live playback testing on this local Docker target (loopback port 8084). Its saved connections are used by the background workers. The inspected configuration has only a Web display and no ESP32/MQTT targets. Start or rebuild this live test with:

```powershell
.\media-wall-start.ps1 -Live
# Equivalent:
docker compose -f deploy/docker/compose.yaml -f deploy/docker/compose.live.yaml up -d --build
```

The live override removes `--preview-only` without changing the image, data mount or loopback port. Background workers then supply the wall's media/artwork and configured weather. Check display targets before activation: ESP32 displays enable panel/MQTT control. Running the base Compose file alone (or the start helper without `-Live`) returns to preview-only mode. Container restarts retain the active command. Production engine/HA configuration remains outside this task.

Restart or stop only this project's service:

```powershell
docker compose -f deploy/docker/compose.yaml restart preview
docker compose -f deploy/docker/compose.yaml stop preview
```

Accounts, sessions and setup progress survive restart/recreation because `/data` is mounted from the project. To preserve the complete private runtime, stop this service, copy `.local/docker-preview/data` into a private backup outside version control, then start it again. Restore only into a stopped instance. These copies contain credentials/session state; they are not source release artifacts.

Run the Python regression independently of household services:

```powershell
docker run --rm --network none --read-only --tmpfs /tmp --entrypoint python media-wall-platform:1.4.0 -m unittest discover -s tests
```

Container acceptance does not verify systemd, native install/rollback scripts, VM boot or physical displays. Evidence is recorded in [verification](verification.md).


For the optional Windows viewer, run scripts/Build-Desktop.ps1 on the build host before rebuilding Docker. The helper produces the ignored service/downloads/MediaWallDisplay-Setup.exe; a single exact .dockerignore exception includes it in runtime images. Other executables and private runtime data remain excluded. When no installer was built, the service still starts normally and Admin offers Open in browser.
