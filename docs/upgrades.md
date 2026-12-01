# Application upgrades and recovery

These workflows change only Media Wall. Debian, Proxmox, Home Assistant and the companion are separate. Review the source/image before maintenance; never `git pull` into an active native release directory. Use reviewed GitHub tags for production releases.

Health verification checks the expected application version, a valid unauthenticated status response and the login page twice. This verifies HTTP startup and settings loading, not provider connectivity, playback, browser rendering or hardware. Backups/deployment records are private and can contain credentials and sessions.

## GitHub release checks

A stable tag matching the application version (for example `v1.4.1`) runs the release workflow. The GitHub Release contains the checksummed native archive for systemd installations, including Proxmox LXC. Docker installations use the existing manually prepared image workflow. Review the commit before tagging and protect the release tags. Servers configured for discovery trust the release assets in the selected private repository.

Configure the **host maintenance worker** by adding this section to its private configuration:

```json
"github": {
  "repository": "DrWize/media-wall",
  "token_file": "/etc/media-wall-maintenance/github-token",
  "installed_version": "1.4.0"
}
```

Set `installed_version` to the version currently running on the server if the installed release name has no version. Later GitHub installs use their registered tag. Keep the token file readable only by the worker account (mode `0600` on Linux) and outside the app and backup directories. Grant the token read access to repository contents. Restart the maintenance worker to load its configuration.

Once the worker has a repository and token-file path configured, open **Updates & recovery → GitHub release checks** through an SSH tunnel or the configured HTTPS gateway. Paste a fine-grained token into **Fine-grained GitHub token** and select **Save GitHub token**. The worker verifies access to the configured repository before replacing the credential. Existing workers need the matching release scripts refreshed as described below before this form appears. The homepage **Check GitHub for updates** button triggers the same release check.

In **Backups & updates**, choose **Daily** or **Weekly** and save. Weekly is the default. **Check for updates** runs without changing the saved schedule. On a native server, a check stages a verified release and leaves activation to **Install update**.

## Windows viewer releases

Windows viewer releases use their own `windows-vX.Y.Z` tags. The Windows build publishes the setup executable and its SHA-256 checksum. Server releases and Windows releases can be published independently.

The host maintenance worker checks both tracks on the selected schedule. An administrator downloads the verified installer under **Backups & updates → Windows viewer**. The version picker lists verified installers cached by the worker, with the latest selected initially. Choose an earlier version to roll the Windows viewer back. Previously verified installers remain available if a subsequent check fails. The installed viewer shows its version in its toolbar. Close it and run the installer to update in place.

An existing native worker needs the updated `maintenance-worker.py` and `github-releases.py` from the reviewed server release. Replace those two files together while the worker is idle, preserving its configuration, exchange, backups, and private state. Restart only the maintenance worker and check its heartbeat. The server release includes the web download controls.

## Portable settings

In **Backups & updates → Portable settings**, export a versioned JSON file. The default omits tokens and passwords. To include them, select **Settings and API credentials** and confirm your administrator password. Keep that file private. Choose **API connections only** to export just saved integration credentials and their connection addresses. Importing that file updates the listed connections and preserves your other settings.

On the destination, create or sign in with its administrator account, then use **Preview import** and review the counts and missing credentials before selecting **Replace settings**. First-time setup links to the same import page. The import keeps the destination account and preserves display IDs. Displays that are new to the destination may need pairing. A settings export carries application configuration and custom logos. Use a complete backup for server recovery.

## One-click admin maintenance

Windows can update native systemd guests over SSH using the launcher below.

<a id="scripted-update-of-192168197"></a>

### Scripted native updates

The Windows launcher defaults to the existing Media Wall VM at `192.168.1.97`. It uses the shared native systemd workflow. Fresh LXC installation and reboot acceptance are tracked in [TODO](../TODO.md#13-roadmap).

Use local Python 3.11+ (the project `.venv` is preferred), Windows OpenSSH `ssh`/`scp`, and existing key-based root access with a trusted host key. Supply a reviewed source bundle from `scripts/build-release.py` and its matching `.tar.gz.sha256` sidecar.

For each new release after `1.3.0-20261121.97.3`, add its exact release ID and a short, single-line description of what changed to [the release description catalog](../scripts/release-descriptions.json). The Windows menu and listings show that description beside the ID. Older releases display by ID alone.

To change the updater destination, save an IPv4 address, IPv6 address or DNS hostname, then check read-only inventory:

```powershell
.\scripts\update-lxc.ps1 -SetAddress "media-wall.example"
.\scripts\update-lxc.ps1 -ListVersions
```

`-SetAddress` writes `.local/lxc-update/address.json` without connecting. Future launches, including the double-click menu, use that address. OpenSSH must already trust the host key under the new address. Finish or recover any pending operation at its recorded address before moving the guest. This setting only controls where the updater connects. Browser bookmarks or saved client URLs that contain an old IP need to be updated separately.

Validate locally first; this performs no SSH operations and does not select the package for deployment:

```powershell
.\scripts\update-lxc.ps1 -Package ".local\releases\media-wall-platform-1.3.0-rc.20261120.1.tar.gz" -ValidateOnly
```

To update the named target, pass the package explicitly:

```powershell
.\scripts\update-lxc.ps1 -Package ".local\releases\media-wall-platform-1.3.0-rc.20261120.1.tar.gz"
```

Omit `-Package` or double-click `update-lxc.cmd` to choose a verified local package or a server backup. The menu shows the installed release and offers cancellation with `0`. No version is selected or repeated automatically. Add each reviewed package and its checksum sidecar to `.local/releases` to make it appear in the menu.

```powershell
.\scripts\update-lxc.ps1
```

Choose **Install** for a new package or **Restore** for a previous snapshot. Restore replaces both code and saved data with that snapshot. A new safety backup preserves the version and data you are leaving and appears in the menu afterward, allowing you to switch back again. Known earlier releases with matching backups are offered through Restore; direct installation of a lower application version over newer data is blocked. Full checksum and archive validation run before any service stop.

A staged release with a missing or mismatched verification receipt is unavailable for installation. Use a fresh release ID when rebuilding after a staging failure. The previous active release and any recovery snapshots remain available.

To inspect the choices without starting an operation:

```powershell
.\scripts\update-lxc.ps1 -ListVersions
```

Combine `-ListVersions` with `-ValidateOnly` to list local packages without contacting the guest. `-ValidateOnly` alone opens a local package chooser. Use `-RestoreBackup` with an exact backup ID shown by `-ListVersions` for an explicit scripted restore. Invalid or incompatible archives are not selectable. The double-click launcher keeps its window open to show the result.

The script checks archive and per-file SHA-256, rejects unsafe/duplicate/link entries before extraction, checks the standard running native installation and storage, transfers into a private job directory, and installs the new runtime separately. The guest runs the Python and JavaScript suites in a private network namespace with loopback enabled. `upgrade.sh` checks the stopped-data backup checksum and archive paths before switching releases. Additional post-activation identity/source/health checks trigger rollback if they fail. A matching already-installed release with a valid deployment receipt is a no-op. This procedure updates the application and retains the installed systemd unit, environment and preview/live mode. The optional GUI worker has its own setup below.

The local and remote deployment locks block concurrent runs. The remote job runs in a transient systemd service, so closing the window or losing SSH does not cancel an accepted deployment. Run the launcher again to inspect a saved job. A recovered failed update still exits nonzero. Interrupted or unrecovered jobs block further deployment until the host is inspected; only after recovery should the `job` field be removed from the local selection record. A completed failed job that recovered can be retried by explicitly selecting the reviewed package again.

The Windows updater shows live command output, including runtime setup, dependency installation, Python test names and JavaScript suite names. It prints an elapsed-time message after 30 seconds of silence. When reattaching, it shows a short excerpt of recent output and then follows new output. Jobs started by older updaters still report their stage summaries.

Local selection and logs: `.local/lxc-update/`. Remote jobs and private output: `/root/media-wall-deploy/jobs/`. Full backups: `/root/media-wall-backups/`. Deployment receipts: `/root/media-wall-deploy/releases/`. Keep the package, receipts, logs and backup until acceptance; checksums establish content consistency, not publisher authenticity. The script does not download releases or provide the repository's still-pending full lint pipeline. Health checks do not prove live playback or physical rendering.

### Admin GUI alternative

Open **Maintenance → Backups & updates**. After the one-time host installation below:

- **Install update** activates the selected verified, prepared release after a complete backup. Failed activation attempts automatic recovery of the old application and matching data.
- **Create backup** creates a complete recovery snapshot and returns the application to its previous running state.
- Select a dated backup and click **Restore this backup**. The visible warning explains that later changes disappear from the restored application; a safety backup preserves the current application/data first.

The screen shows host progress and reconnects after application restarts. Refreshing the browser does not cancel work. A lost connection offers a retry using the same request ID so the operation cannot run twice. If restored sessions invalidate your login, sign in again. Settings export remains a separate, settings-only download.

Only administrators with valid CSRF tokens can submit operations. Display access cannot use these APIs. The web application has no Docker socket, root shell or ability to supply commands, paths or release URLs. A separately installed host worker reads a narrow request inbox; its private registry, logs, operation journal and recovery archives stay outside application data and survive rollback. Keep these directories private and retain their backups/images until acceptance. Checksums verify registered content; they are not a publisher signature or release review.

### One-time Docker host installation

Use the host Python 3.11+ with Docker access. First install a reviewed application image containing the maintenance GUI. This bootstrap is separate from future one-click updates. For an existing installation, pass its active Compose file when available; otherwise use its existing base Compose file. The installer captures the running container's immutable image, actual preview/live mode, environment, data mount and fixed loopback port. It writes a private runtime copy and Compose file without restarting the application:

```powershell
python scripts/install-maintenance.py --backend docker --compose deploy/docker/compose.yaml --url http://127.0.0.1:8084
docker compose -p media-wall-platform-preview -f .local/maintenance-host/compose.json up -d --no-build --pull never
./deploy/docker/install-maintenance-task.ps1 -Configuration .local/maintenance-host/config.json
```

On Windows the task runs hidden at user logon; Docker Desktop and that user's session must be running. The PowerShell start/stop helpers retain this configuration, then the lifecycle pin after the first operation. Custom project names/ports require matching `--project`/`--url` installation options and their own Compose commands.

On Linux run the Python installation step as root to set inbox ownership for container UID 10001. Activate the generated `compose.json`, install the generated `media-wall-maintenance.service` into `/etc/systemd/system/`, then run `systemctl daemon-reload` and `systemctl enable --now media-wall-maintenance`. The generated unit uses absolute paths to the prepared host runtime. No Docker socket is mounted into the application.

Register a reviewed, already built image through the **stable host runtime**, using a unique release ID:

```powershell
python .local/maintenance-host/scripts/maintenance-worker.py --config .local/maintenance-host/config.json prepare --id reviewed-release --source media-wall-platform:reviewed-release
```

The worker pins the image digest, checks GUI protocol compatibility and revalidates before activation. The prepared update appears within 30 seconds. Images are not downloaded or published by the GUI. Docker backup records remain in `.local/lifecycle/PROJECT`; the host registry and logs remain in `.local/maintenance-host/state`.

### One-time native LXC host installation

The Windows SSH updater checks the worker after a successful GUI-capable application update. It bootstraps a missing worker and restarts the app once to load its systemd override. Subsequent updates preserve the worker and backup state and verify that it reports the new release. The updater reports worker errors separately from the application update result. An existing incomplete installation needs inspection.

For a manual bootstrap, run these commands from the installed GUI-capable release as root:

```sh
python3 scripts/install-maintenance.py --backend native
systemctl daemon-reload
systemctl enable --now media-wall-maintenance
systemctl restart media-wall
```

This installs a stable host runtime at `/opt/media-wall-maintenance`, private configuration under `/etc/media-wall-maintenance`, private state/backups under `/var/lib/media-wall-maintenance`, and the request exchange outside application data. The app stays unprivileged; its systemd override grants write access only to the request inbox. An existing host runtime is never silently replaced.

Stage and test the next release with `deploy/native/update.sh` as usual. Then register its exact directory ID:

```sh
python3 /opt/media-wall-maintenance/scripts/maintenance-worker.py --config /etc/media-wall-maintenance/config.json prepare --id reviewed-release --source /opt/media-wall/releases/reviewed-release
```

The worker requires root-managed source and records file hashes/symlink destinations, excluding volatile Python bytecode. It rechecks that manifest before activation. Only GUI-capable prepared releases and this worker's complete backups are offered. Updating the host worker itself remains a separate reviewed installation task.

### Download and re-import a native backup

On a workstation with SSH access, start a local forward and sign in to the maintenance page at `http://127.0.0.1:18080/maintenance`.

```powershell
ssh -N -L 127.0.0.1:18080:127.0.0.1:8080 root@192.168.1.97
```

Select a complete backup and click **Download selected backup**. The archive contains saved credentials. To use a download later, select the file under **Upload backup**, click **Validate upload**, then review the source, release and date before confirming **Restore this backup**. Validation registers the archive without replacing current settings. Keep the worker’s private backup records when removing an archive from the server. They let the same installation verify an uploaded copy without relying on its filename. A new installation without those records still requires native host-side recovery. Older backup records use the guest hostname at migration when no historical hostname was captured.

A trusted HTTPS reverse proxy on the guest can also serve transfers. Set `MEDIA_WALL_BACKUP_TLS_PROXY=1` on the app only when that proxy connects over loopback, overwrites `X-Forwarded-Proto` with the actual protocol, and accepts transfer requests only over HTTPS. Direct LAN HTTP does not serve backup files.

Existing native hosts need the new application release and a reviewed update of the stable worker script. With maintenance idle, keep a private copy of the current worker, atomically replace `/opt/media-wall-maintenance/scripts/maintenance-worker.py` with the script from the newly activated release, and restart `media-wall-maintenance`. Keep the existing configuration, exchange and state directories.

### Interrupted operations

Worker startup converts a persisted running operation to **interrupted** and blocks further mutations. Failed recovery also stays blocked. Do not remove a lock or force another operation from the browser. Stop the worker, inspect its private operation log and any surviving helper processes, verify or restore the application and matching data using the retained recovery artifacts, then reconcile with the exact inspected image digest or native release ID:

```sh
python3 /opt/media-wall-maintenance/scripts/maintenance-worker.py --config /etc/media-wall-maintenance/config.json reconcile --expected-installed reviewed-release --acknowledge-inspection
```

For Docker use its stable runtime/config paths and an immutable `sha256:...` image ID. Reconciliation requires an idle worker, no recorded live helper, matching installed identity, no outstanding lifecycle lock, and passing application health checks. A stopped installation must be recovered and started for this check. Restart the worker afterward. This is exceptional host recovery, not a routine GUI step. Power loss and storage failure cannot guarantee automatic recovery.

## CLI workflows and recovery reference

## Docker

The helper supports the supplied single-service Compose layout, one `/data` bind mount and a loopback HTTP port. Custom/multi-service/remote deployments need separate review. Requirements: local Python 3.11+ and Docker Compose. Build/pull the reviewed image **before** stopping anything, using a distinct tag:

```powershell
docker build -f deploy/docker/Dockerfile -t media-wall-platform:reviewed-release .
python scripts/docker-lifecycle.py upgrade --compose deploy/docker/compose.yaml --image media-wall-platform:reviewed-release
```

For the first upgrade of a live installation, also pass `--compose deploy/docker/compose.live.yaml`. The helper preserves the actual container command, environment, data mount and loopback port, including preview/live mode. Other Compose settings come from the supplied reviewed configuration. Changed data paths are rejected. A stopped service starts briefly for verification and then stops again.

Both images are pinned to immutable local image IDs. The helper checks the current application, stops it, creates a checksummed data archive, recreates the service and checks the new application. Failed activation restores the previous image **and matching data**, then verifies recovery. A failed upgrade returns nonzero even after successful recovery.

The printed recovery directory is under `.local/lifecycle/media-wall-platform-preview/`. Keep it and the previous image until acceptance. Windows backup privacy inherits the workspace ACL; use a private drive/account. Linux directories/files are created privately. Do not prune recovery images or publish these records.

After the first managed upgrade, use its pinned deployment for subsequent upgrades:

```powershell
python scripts/docker-lifecycle.py upgrade --compose .local/lifecycle/media-wall-platform-preview/active.json --image media-wall-platform:next-reviewed-release
```

Use `./media-wall-start.ps1` and `./media-wall-stop.ps1` for routine operation. With a managed deployment, start retains the selected image/mode and does not rebuild. Explicit `-Live` or `-Preview` changes mode. Other hosts can use `docker compose -p media-wall-platform-preview -f .local/lifecycle/media-wall-platform-preview/active.json up -d --no-build --pull never`. The original base Compose command bypasses the pinned deployment.

Rollback takes the printed transaction directory, not an old image tag:

```powershell
python scripts/docker-lifecycle.py rollback --transaction .local/lifecycle/media-wall-platform-preview/TRANSACTION
```

Rollback validates the checksum before stopping, saves current data/image configuration in a safety transaction, then restores the selected image/data pair. If activation fails it attempts to restore the safety transaction. Changes after the selected backup disappear from the rolled-back app but remain in that safety backup. Recheck account login, display access and media afterward.

For a custom project/port, put `--project NAME` before `upgrade` and `--url http://127.0.0.1:PORT` after it. Records live in `.local/lifecycle/NAME/`; use that project and its active JSON for routine Compose commands. The PowerShell helpers target only the default project.

## Native LXC

Fresh installation follows [native installation](vm-installation.md); general LXC install/reboot acceptance remains pending. Existing installations must use `/opt/media-wall/current`, the `media-wall` systemd service and standard private configuration/data paths. Python 3, Node.js, `flock`, tar and inherited runtime-installer prerequisites are required. Helpers run as root; the app remains unprivileged.

Verify/extract the reviewed source bundle into a **separate staging directory**. From there, use a new release ID and backup filename:

```sh
sudo bash deploy/native/update.sh "$PWD" reviewed-release
sudo install -d -m 700 /root/media-wall-backups
sudo bash deploy/native/upgrade.sh reviewed-release /root/media-wall-backups/pre-reviewed-release.tar.gz
sudo systemctl status media-wall --no-pager
sudo journalctl -u media-wall -n 40 --no-pager
```

`update.sh` stages an isolated runtime and runs Python/JavaScript tests. `upgrade.sh` backs up the stopped service, switches the release symlink, starts the application and verifies HTTP health. Existing systemd units, environment, timer policy and preview override remain intact. It does not use fresh-install `activate.sh`, which installs units. Failure restores the full snapshot, including settings/sessions, and verifies recovery if the service originally ran. Originally stopped installations return to stopped after verification. Backups must be outside application/configuration/data trees.

For a different local port, provide the URL as the third argument. Checks allow 60 seconds by default; `MEDIA_WALL_HEALTH_TIMEOUT` adjusts this. An upgrade failure returns nonzero even after successful recovery.

Explicit rollback restores a complete snapshot and first creates a safety backup:

```sh
sudo bash deploy/native/rollback.sh /root/media-wall-backups/pre-reviewed-release.tar.gz /root/media-wall-backups/pre-rollback.tar.gz
```

**Changed interface:** `rollback.sh` now accepts a trusted backup archive and new safety-backup filename. The former release-ID-only interface is unsupported because it could combine old code with migrated data. Keep the reviewed staging directory so recovery helpers remain available independently of the active release.

## Interrupted operations and acceptance

Do not run concurrent lifecycle/manual start/stop operations. Native upgrade/rollback share a `flock`; Docker uses a per-project operation lock. After power loss or forced termination, inspect the release/image, logs and backup before restarting. Remove a stale Docker lock only after confirming no lifecycle operation remains. Use the printed transaction with `rollback`; if recovery also fails, keep the service stopped and retain all backups for manual recovery. Disk failure, exhausted storage and power-loss recovery are not guaranteed.

Docker regression uses real disposable containers and synthetic data. Native regression exercises Bash/tar/filesystem/HTTP behavior with simulated systemd. Neither proves native LXC boot behavior. A separately named LXC test guest remains required for fresh installation, real service/reboot persistence and failure/restore acceptance. See [verification](verification.md).
