#!/bin/bash
# Activate an already staged/tested release, with matching-data recovery.
set -euo pipefail
[[ $EUID == 0 ]] || { echo 'Run with sudo.' >&2; exit 1; }
release_id=${1:?Usage: upgrade.sh RELEASE_ID NEW_BACKUP.tar.gz [LOCAL_HEALTH_URL]}
archive=${2:?Usage: upgrade.sh RELEASE_ID NEW_BACKUP.tar.gz [LOCAL_HEALTH_URL]}
health_url=${3:-http://127.0.0.1:8080}
[[ $# -le 3 && $release_id =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || exit 1
script_dir=$(dirname "$(readlink -f "$0")")
release_root=/opt/media-wall/releases/$release_id
previous=$(readlink -f /opt/media-wall/current)
[[ -x $release_root/.venv/bin/python && -f $release_root/service/version.py && $previous != "$release_root" ]] || exit 1
[[ -f $previous/service/version.py && -f /etc/systemd/system/media-wall.service ]] || exit 1
exec 9>/run/lock/media-wall-lifecycle.lock
flock -n 9 || { echo 'Another lifecycle operation is running.' >&2; exit 1; }
export MEDIA_WALL_LIFECYCLE_LOCKED=1
was_active=false
systemctl is-active --quiet media-wall && was_active=true
# Verify the baseline before touching it. A stopped installation stays stopped afterward.
if $was_active; then
  python3 "$script_dir/../../scripts/check-health.py" --url "$health_url" --version-file "$previous/service/version.py" --timeout "${MEDIA_WALL_HEALTH_TIMEOUT:-60}"
fi
backup_ready=false
recover() {
  status=$?
  trap - EXIT
  if [[ $status != 0 ]] && $backup_ready; then
    echo 'Activation failed; restoring the previous release and matching data.' >&2
    echo 'STAGE: Recovering previous installation'
    systemctl stop media-wall
    if bash "$script_dir/restore.sh" "$archive"; then
      if $was_active; then
        systemctl start media-wall
        if ! python3 "$script_dir/../../scripts/check-health.py" --url "$health_url" --version-file "$previous/service/version.py" --timeout "${MEDIA_WALL_HEALTH_TIMEOUT:-60}"; then
          systemctl stop media-wall
          echo 'RECOVERY: failed'
          exit "$status"
        fi
      fi
      echo 'RECOVERY: healthy'
    else
      systemctl stop media-wall
      echo 'RECOVERY: failed'
      echo "Recovery failed. Keep the service stopped and restore trusted backup: $archive" >&2
    fi
  elif [[ $status != 0 ]] && $was_active; then
    systemctl start media-wall
  fi
  exit "$status"
}
trap recover EXIT
systemctl stop media-wall
bash "$script_dir/backup.sh" "$archive"
(cd "$(dirname "$archive")" && sha256sum --check "$(basename "$archive").sha256")
python3 "$script_dir/validate-backup.py" "$archive"
backup_ready=true
echo 'STAGE: Activating prepared update'
printf '%s\n' "$previous" > /opt/media-wall/previous-release
ln -s "$release_root" /opt/media-wall/current.upgrade
mv -Tf /opt/media-wall/current.upgrade /opt/media-wall/current
# Keep the installed unit, environment, preview override and timer policy intact.
systemctl start media-wall
echo 'STAGE: Checking application health'
python3 "$script_dir/../../scripts/check-health.py" --url "$health_url" --version-file "$release_root/service/version.py" --timeout "${MEDIA_WALL_HEALTH_TIMEOUT:-60}"
if ! $was_active; then systemctl stop media-wall; fi
trap - EXIT
echo "Upgrade healthy; matching recovery backup: $archive"
