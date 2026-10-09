#!/bin/bash
# Preserve current state, then select an already-tested previous release.
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
release_id=${1:?Usage: rollback.sh PREVIOUS_RELEASE NEW_BACKUP_FILE.tar.gz}
destination=${2:?Usage: rollback.sh PREVIOUS_RELEASE NEW_BACKUP_FILE.tar.gz}
[[ $release_id =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || exit 1
[[ -x /opt/media-wall/releases/$release_id/.venv/bin/python ]] || exit 1
[[ $(readlink -f /opt/media-wall/current) != /opt/media-wall/releases/$release_id ]] || { echo 'Already running this release.' >&2; exit 1; }
script_dir=$(dirname "$(readlink -f "$0")")
mode=()
if systemctl show media-wall -p ExecStart --value | grep -q -- '--preview-only'; then mode=(--preview-only); fi
bash "$script_dir/backup.sh" "$destination"
bash "$script_dir/activate.sh" "$release_id" "${mode[@]}"
