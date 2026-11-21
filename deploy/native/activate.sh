#!/bin/bash
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
release_id=${1:?Usage: activate.sh RELEASE_ID [--preview-only]}
[[ $# -le 2 && ( ${2:-} == '' || ${2:-} == --preview-only ) ]] || { echo 'Usage: activate.sh RELEASE_ID [--preview-only]' >&2; exit 1; }
[[ $release_id =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]] || exit 1
release_root=/opt/media-wall/releases/$release_id
[[ -x $release_root/.venv/bin/python && -f /etc/media-wall/display-service.yaml ]] || exit 1
unit_source=$(dirname "$(readlink -f "$0")")/media-wall.service
[[ -f $unit_source ]] || exit 1
reset_source=$(dirname "$unit_source")/media-wall-reset-admin
[[ -f $reset_source ]] || exit 1
systemctl stop media-wall.service 2>/dev/null || true
if [[ -L /opt/media-wall/current ]]; then readlink -f /opt/media-wall/current > /opt/media-wall/previous-release; fi
ln -s "$release_root" /opt/media-wall/current.new
mv -Tf /opt/media-wall/current.new /opt/media-wall/current
install -m 644 "$unit_source" /etc/systemd/system/media-wall.service
install -m 755 "$reset_source" /usr/local/sbin/media-wall-reset-admin
for unit in media-wall-update-review.service media-wall-update-review.timer; do
  install -m 644 "$(dirname "$unit_source")/$unit" /etc/systemd/system/"$unit"
done
install -d -m 755 /etc/systemd/system/media-wall.service.d
if [[ ${2:-} == --preview-only ]]; then
  cat > /etc/systemd/system/media-wall.service.d/staging.conf <<'UNIT'
[Service]
ExecStart=
ExecStart=/opt/media-wall/current/.venv/bin/python -m service.app --config /etc/media-wall/display-service.yaml --data /var/lib/media-wall --web-host 0.0.0.0 --web-port 8080 --preview-only
UNIT
else
  [[ ! -e /etc/systemd/system/media-wall.service.d/staging.conf ]] || mv /etc/systemd/system/media-wall.service.d/staging.conf /etc/media-wall/staging.conf.saved
fi
systemctl daemon-reload
systemctl enable --now media-wall-update-review.timer
systemctl enable --now media-wall.service
systemctl is-active media-wall.service
