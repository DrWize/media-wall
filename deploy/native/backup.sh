#!/bin/bash
# A consistent, private backup; restores the original running/stopped state.
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
destination=${1:?Usage: backup.sh ABSOLUTE_BACKUP_FILE.tar.gz}
[[ $destination == /* && ! -e $destination ]] || { echo 'Use a new absolute backup path.' >&2; exit 1; }
was_active=false
systemctl is-active --quiet media-wall && was_active=true
restore_state() { if $was_active; then systemctl start media-wall; fi; }
trap restore_state EXIT
systemctl stop media-wall
umask 077
paths=(etc/media-wall var/lib/media-wall opt/media-wall/current opt/media-wall/releases opt/media-wall/python opt/media-wall/tools etc/systemd/system/media-wall.service etc/systemd/system/media-wall.service.d)
[[ ! -f /opt/media-wall/previous-release ]] || paths+=(opt/media-wall/previous-release)
for unit in media-wall-update-review.service media-wall-update-review.timer; do
  [[ ! -f /etc/systemd/system/$unit ]] || paths+=(etc/systemd/system/$unit)
done
for policy in etc/apt/apt.conf.d/52media-wall-security etc/systemd/journald.conf.d/media-wall.conf; do
  [[ ! -f /$policy ]] || paths+=("$policy")
done
tar -czf "$destination" -C / "${paths[@]}"
(cd "$(dirname "$destination")"; sha256sum "$(basename "$destination")" > "$(basename "$destination").sha256")
echo "Backup saved: $destination"
