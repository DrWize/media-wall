#!/bin/bash
# Restore code, data, configuration and mode from a trusted pre-upgrade snapshot.
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
archive=${1:?Usage: rollback.sh TRUSTED_BACKUP.tar.gz NEW_SAFETY_BACKUP.tar.gz [LOCAL_HEALTH_URL]}
safety=${2:?Usage: rollback.sh TRUSTED_BACKUP.tar.gz NEW_SAFETY_BACKUP.tar.gz [LOCAL_HEALTH_URL]}
health_url=${3:-http://127.0.0.1:8080}
[[ $# -le 3 ]] || exit 1
script_dir=$(dirname "$(readlink -f "$0")")
archive=$(readlink -f "$archive")
[[ -f $archive && -f $archive.sha256 ]] || exit 1
case "$archive" in /etc/media-wall/*|/var/lib/media-wall/*|/opt/media-wall/*) echo 'Keep backups outside application directories.' >&2; exit 1;; esac
(cd "$(dirname "$archive")"; sha256sum --check "$(basename "$archive").sha256")
python3 "$script_dir/validate-backup.py" "$archive"
exec 9>/run/lock/media-wall-lifecycle.lock
flock -n 9 || { echo 'Another lifecycle operation is running.' >&2; exit 1; }
export MEDIA_WALL_LIFECYCLE_LOCKED=1
was_active=false
systemctl is-active --quiet media-wall && was_active=true
backup_ready=false
recover() {
  status=$?
  trap - EXIT
  if [[ $status != 0 ]] && $backup_ready; then
    echo 'STAGE: Recovering previous installation'
    systemctl stop media-wall
    bash "$script_dir/restore.sh" "$safety" || { echo 'RECOVERY: failed'; exit "$status"; }
    if $was_active; then
      systemctl start media-wall
      if ! python3 "$script_dir/../../scripts/check-health.py" --url "$health_url" --version-file /opt/media-wall/current/service/version.py --timeout "${MEDIA_WALL_HEALTH_TIMEOUT:-60}"; then
        systemctl stop media-wall
        echo 'RECOVERY: failed'
        exit "$status"
      fi
    fi
    echo 'RECOVERY: healthy'
  fi
  if $was_active; then systemctl start media-wall; else systemctl stop media-wall; fi
  exit "$status"
}
trap recover EXIT
systemctl stop media-wall
bash "$script_dir/backup.sh" "$safety"
(cd "$(dirname "$safety")" && sha256sum --check "$(basename "$safety").sha256")
python3 "$script_dir/validate-backup.py" "$safety"
backup_ready=true
echo 'STAGE: Restoring selected backup'
bash "$script_dir/restore.sh" "$archive"
systemctl start media-wall
echo 'STAGE: Checking application health'
python3 "$script_dir/../../scripts/check-health.py" --url "$health_url" --version-file /opt/media-wall/current/service/version.py --timeout "${MEDIA_WALL_HEALTH_TIMEOUT:-60}"
if ! $was_active; then systemctl stop media-wall; fi
trap - EXIT
echo "Rollback healthy; pre-rollback safety backup: $safety"
