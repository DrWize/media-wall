#!/bin/bash
# Only use a trusted local archive made by backup.sh.
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
archive=${1:?Usage: restore.sh TRUSTED_BACKUP.tar.gz}
[[ -f $archive && -f $archive.sha256 ]] || exit 1
(cd "$(dirname "$archive")"; sha256sum --check "$(basename "$archive").sha256")
tar -tzf "$archive" | python3 -c 'import sys; allowed=("etc/media-wall", "var/lib/media-wall", "opt/media-wall", "etc/systemd/system/media-wall", "etc/apt/apt.conf.d/52media-wall-security", "etc/systemd/journald.conf.d/media-wall.conf"); entries=[line.rstrip("\n") for line in sys.stdin]; assert all(not name.startswith("/") and ".." not in name.split("/") and name.startswith(allowed) for name in entries), "Unexpected archive path"'
systemctl stop media-wall
if [[ -d /var/lib/media-wall ]]; then mv /var/lib/media-wall "/var/lib/media-wall.before-restore-$(date +%s)"; fi
if [[ -d /etc/systemd/system/media-wall.service.d ]]; then mv /etc/systemd/system/media-wall.service.d "/etc/media-wall/service-overrides.before-restore-$(date +%s)"; fi
tar -xzf "$archive" -C /
chown -R media-wall:media-wall /var/lib/media-wall
systemctl daemon-reload
systemctl enable --now media-wall-update-review.timer
systemctl enable --now media-wall
systemctl is-active media-wall
