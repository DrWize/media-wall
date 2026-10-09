# Own VM installation

Target a new Debian 13 amd64 VM. Initial evaluation sizing: 1 vCPU, 1 GB RAM and 8 GB disk; adjust from cache/device/load evidence. Assign its own hostname/address/data. No VM ID or IP is assigned by this bootstrap.

The inherited installer uses isolated uv-managed Python 3.14, hashed dependencies, an unprivileged service user and systemd. These commands are for the new VM, not local Windows or an existing production VM.

## Stage on the new VM

Copy the release source excluding .git/.venv/.local/private files. In the source directory:

```sh
sudo bash deploy/native/setup-debian.sh
sudo bash deploy/native/install.sh "$PWD" bootstrap-20261009
sudo install -o root -g media-wall -m 640 config/vm-web.example.yaml /etc/media-wall/display-service.yaml
sudo install -o root -g media-wall -m 640 deploy/native/environment.example /etc/media-wall/environment
sudo bash deploy/native/activate.sh bootstrap-20261009 --preview-only
sudo systemctl status media-wall
sudo journalctl -u media-wall -n 40 --no-pager
```

Open http://<new-vm-address>:8080/admin; use the journal's setup code privately to create the account. This is inherited Admin, not the new wizard. Preview leaves HA/MQTT workers stopped.

## Configure and activate

Configure this installation's own HA connection and actual players in Admin; begin with a Web display. Replace placeholder entities before live use. MQTT is only needed for ESP32; never import the old household's settings by default.

```sh
sudo bash deploy/native/activate.sh bootstrap-20261009
sudo systemctl status media-wall
```

Verify auth, state/artwork, restart persistence and new Web pairing. Use standalone viewer acceptance until the HA companion exists.

Paths: /opt/media-wall/releases, private /etc/media-wall, private /var/lib/media-wall. Native helpers support backup/restore/update/rollback; review arguments before operating the new target. Configure update-review environment before using automated checks.

No VM has been provisioned or modified by creating this project.
