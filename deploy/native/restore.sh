#!/bin/bash
# Only use a trusted local archive made by backup.sh. Preserve service state.
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
archive=${1:?Usage: restore.sh TRUSTED_BACKUP.tar.gz}
archive=$(readlink -f "$archive")
[[ -f $archive && -f $archive.sha256 ]] || exit 1
case "$archive" in /etc/media-wall/*|/var/lib/media-wall/*|/opt/media-wall/*) echo 'Keep the backup outside the restored directories.' >&2; exit 1;; esac
(cd "$(dirname "$archive")"; sha256sum --check "$(basename "$archive").sha256")
script_dir=$(dirname "$(readlink -f "$0")")
python3 "$script_dir/validate-backup.py" "$archive"
was_active=false
systemctl is-active --quiet media-wall && was_active=true
systemctl stop media-wall
saved=$(mktemp -d /var/lib/media-wall.before-restore-XXXXXXXX)
chmod 700 "$saved"
if [[ -d /var/lib/media-wall ]]; then mv /var/lib/media-wall "$saved/data"; fi
if [[ -d /etc/media-wall ]]; then mv /etc/media-wall "$saved/config"; fi
if [[ -d /etc/systemd/system/media-wall.service.d ]]; then mv /etc/systemd/system/media-wall.service.d "$saved/service-overrides"; fi
tar -xzf "$archive" -C /
chown -R media-wall:media-wall /var/lib/media-wall
systemctl daemon-reload
if $was_active; then
  systemctl start media-wall
  systemctl is-active media-wall
fi
echo "Restored backup; prior files retained privately at $saved"
