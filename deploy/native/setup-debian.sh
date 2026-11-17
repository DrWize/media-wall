#!/bin/bash
# Operating-system prerequisites and bounded, unattended security updates.
set -euo pipefail
[[ $EUID == 0 ]] || exit 1
source /etc/os-release
[[ $ID == debian && $VERSION_ID == 13 ]] || { echo 'Debian 13 required.' >&2; exit 1; }
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl qemu-guest-agent unattended-upgrades python3-venv nodejs
install -d -m 755 /etc/systemd/journald.conf.d
cat > /etc/systemd/journald.conf.d/media-wall.conf <<'POLICY'
[Journal]
SystemMaxUse=64M
RuntimeMaxUse=16M
SystemMaxFileSize=16M
POLICY
cat > /etc/apt/apt.conf.d/52media-wall-security <<'POLICY'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
#clear Unattended-Upgrade::Origins-Pattern;
Unattended-Upgrade::Origins-Pattern { "origin=Debian,codename=trixie-security,label=Debian-Security"; };
Unattended-Upgrade::Automatic-Reboot "false";
POLICY
systemctl restart systemd-journald
systemctl enable --now qemu-guest-agent apt-daily.timer apt-daily-upgrade.timer
