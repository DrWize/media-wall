# Native installation reference (LXC acceptance pending)

The current production target is native Debian in an unprivileged Proxmox LXC, without nested Docker. These existing VM-oriented helpers are the starting point, not a validated LXC installer. Follow the 1.3 roadmap in [TODO](../TODO.md#13-roadmap) before production use. Future installation checks/documentation cover required packages; ongoing Debian/Proxmox OS updates remain outside scope. Historical VM preparation below is retained as reference.

The authorized local Docker installation is also available as an [isolated Linux preview/test target](docker-preview.md). It does not complete the native VM/systemd checks below.

Target a new Debian 13 amd64 VM. Initial evaluation sizing: 1 vCPU, 1 GB RAM and 8 GB disk; adjust from cache/device/load evidence. Assign its own hostname/address/data. No VM ID or IP is assigned by this bootstrap.

The inherited installer uses isolated uv-managed Python 3.14, hashed dependencies, an unprivileged service user and systemd. These commands are for the new VM, not local Windows or an existing production VM.

## Prepare a source bundle locally

From this project's Windows checkout:

```powershell
.\.venv\Scripts\python.exe scripts/build-release.py --release-id preview-20261011
```

This creates a source archive and SHA-256 sidecar under ignored `.local/releases/`. The builder includes Git-visible source and new project files, rejects private/generated paths and selected credential patterns, preserves binary assets, and normalizes text line endings for Linux. It does not package the local environment, accounts, sessions, caches or installers. Review the source changes before building; this is a working-tree bundle rather than a committed release.

Copy only the archive and checksum to the separately named new VM. Do not copy the development checkout or private `.local` test data. On that VM, verify and extract:

```sh
sha256sum --check media-wall-platform-preview-20261011.tar.gz.sha256
tar -xzf media-wall-platform-preview-20261011.tar.gz
cd media-wall-platform-preview-20261011
```

## Stage on the new VM

Use the verified extracted source bundle. In its source directory:

```sh
sudo bash deploy/native/setup-debian.sh
sudo bash deploy/native/install.sh "$PWD" preview-20261011
sudo install -o root -g media-wall -m 640 config/vm-web.example.yaml /etc/media-wall/display-service.yaml
sudo install -o root -g media-wall -m 640 deploy/native/environment.example /etc/media-wall/environment
sudo bash deploy/native/activate.sh preview-20261011 --preview-only
sudo systemctl status media-wall
sudo journalctl -u media-wall -n 40 --no-pager
```

Open http://<new-vm-address>:8080/login, choose your administrator username/password, then use Base setup â†’ Connections â†’ Homes & rooms â†’ Displays. Preview mode leaves background HA/MQTT workers stopped; live draft previews read selected providers on request.

## Configure and activate

Configure this installation's own HA connection and players through the wizard; begin with a Browser/tablet display. The fresh template contains no placeholder devices. MQTT is only needed for ESP32; never import the old household's settings by default.

```sh
sudo bash deploy/native/activate.sh preview-20261011
sudo systemctl status media-wall
```

Verify auth, state/artwork, restart persistence and new Web pairing. Use standalone viewer acceptance first; the initial HA companion exists, but its remaining browser/editor acceptance is tracked separately.

## Reset a forgotten administrator password

From the native LXC/VM console or an SSH session, run:

```sh
sudo media-wall-reset-admin
```

The command clears the administrator account and active web sessions, then restores the service to its prior running or stopped state. It retains connections, displays, media settings and other application data. Open `/login` afterward to create a new administrator account with a password of at least 10 characters.

Paths: /opt/media-wall/releases, private /etc/media-wall, private /var/lib/media-wall. Existing installations should follow the [upgrade/recovery procedure](upgrades.md): stage/test, back up stopped data, preserve installed units/mode, activate and verify HTTP health. Rollback restores a matching snapshot. Configure update-review environment before automated checks.

## VM acceptance still required

Record the new VM ID, hostname/address and access method before provisioning or deploying. Then verify preview-only staging, first-run account creation, all four tabs, fresh provider connections and Browser/tablet state/artwork. Restart the service and reboot the VM; verify accounts, sessions, settings and display access persist.

Use the native backup/restore helpers with a synthetic test installation first. Verify archive integrity, restored settings/access and original running/stopped-state behaviour before accepting recovery. Actual Debian/systemd/backup/restore and live media acceptance remain unchecked until performed on the named target.

Local helper regression uses `scripts/verify-native-recovery.py` inside a disposable root container, with temporary native directories and simulated `systemctl`. It exercises real Bash/tar/filesystem operations, never the preview's persistent data. Restore validates archive paths and link destinations before stopping the service, preserves whether it was running, and retains prior config/data privately. Keep backup archives outside `/etc/media-wall`, `/var/lib/media-wall` and `/opt/media-wall`. Restore leaves the existing service/timer enablement unchanged; it does not automatically activate a stopped installation.

The existing `192.168.1.97` Media Wall guest reports KVM and runs Debian 13 under systemd. Use the [fixed-target update workflow](upgrades.md#scripted-update-of-192168197) for that VM. Fresh LXC installation, reboot and recovery acceptance remain tracked above.
