#!/bin/bash
# Provision an SSH account for forwarding to the Media Wall web service.
set -euo pipefail

[[ $EUID == 0 && $# == 2 ]] || {
  echo 'Run as root: setup-lxc-ssh.sh PUBLIC_KEY_FILE LAN_HOSTNAME_OR_IPV4' >&2
  exit 1
}
key_file=$1
host=$2
account=mediawall-admin
ssh_config=/etc/ssh/sshd_config.d/60-media-wall.conf
key_path=/etc/ssh/media-wall-admin.pub
metadata=/etc/media-wall/ssh-host

[[ $host =~ ^[A-Za-z0-9]([A-Za-z0-9.-]{0,251}[A-Za-z0-9])?$ ]] || {
  echo 'Enter a LAN hostname or IPv4 address.' >&2
  exit 1
}
[[ -x /usr/sbin/sshd ]] || {
  echo 'Install openssh-server in the LXC before provisioning the tunnel account.' >&2
  exit 1
}
[[ -f $key_file ]] || exit 1
mapfile -t lines < "$key_file"
[[ ${#lines[@]} == 1 ]] || { echo 'Supply one SSH public key.' >&2; exit 1; }
read -r type key _ <<< "${lines[0]}"
[[ $type =~ ^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521))$ && $key =~ ^[A-Za-z0-9+/]+=*$ ]] || {
  echo 'Supply a plain OpenSSH public key.' >&2
  exit 1
}

work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
printf '%s %s\n' "$type" "$key" > "$work/key"
ssh-keygen -lf "$work/key" >/dev/null

if getent passwd "$account" >/dev/null && [[ ! -f $ssh_config ]]; then
  echo 'The SSH account already exists outside Media Wall provisioning.' >&2
  exit 1
fi

cat > "$work/config" <<'SSH'
# Managed by Media Wall setup-lxc-ssh.sh.
Match User mediawall-admin
    AuthenticationMethods publickey
    PubkeyAuthentication yes
    AuthorizedKeysFile /etc/ssh/media-wall-admin.pub
    AuthorizedKeysCommand none
    PasswordAuthentication no
    KbdInteractiveAuthentication no
    AllowTcpForwarding local
    PermitOpen 127.0.0.1:8080
    AllowStreamLocalForwarding no
    AllowAgentForwarding no
    X11Forwarding no
    PermitTunnel no
    PermitTTY no
    PermitUserRC no
    MaxSessions 0
Match all
SSH

install -d -m 755 /run/sshd
new_config=false
if [[ -f $ssh_config ]]; then
  cmp -s "$work/config" "$ssh_config" || {
    echo 'Existing Media Wall SSH configuration differs. Review it in Proxmox.' >&2
    exit 1
  }
else
  install -m 644 "$work/config" "$ssh_config"
  new_config=true
fi

if ! /usr/sbin/sshd -t || ! /usr/sbin/sshd -T -C "user=$account,host=localhost,addr=127.0.0.1" | \
  grep -Fx 'permitopen 127.0.0.1:8080' >/dev/null; then
  if $new_config; then rm -f -- "$ssh_config"; fi
  echo 'OpenSSH rejected or did not load the tunnel restrictions.' >&2
  exit 1
fi

# Debian's socket-activated sshd must reacquire its socket from systemd.
if $new_config && systemctl is-active --quiet ssh.service; then
  operation=reload
  if systemctl is-active --quiet ssh.socket; then operation=restart; fi
  if ! systemctl "$operation" ssh.service; then
    rm -f -- "$ssh_config"
    systemctl restart ssh.service
    exit 1
  fi
fi
getent passwd "$account" >/dev/null ||
  useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin "$account"
printf 'restrict,port-forwarding,permitopen="127.0.0.1:8080" %s %s\n' "$type" "$key" > "$work/authorized-key"
install -m 644 "$work/authorized-key" "${key_path}.new"
mv -Tf "${key_path}.new" "$key_path"
install -d -m 750 -o root -g media-wall /etc/media-wall
printf '%s\n' "$host" > "$work/host"
install -m 644 "$work/host" "${metadata}.new"
mv -Tf "${metadata}.new" "$metadata"
echo 'Tunnel account provisioned. Manage the SSH service from the Proxmox console.'
