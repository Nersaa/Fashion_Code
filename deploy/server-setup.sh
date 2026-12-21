#!/bin/sh
# Prepares a fresh Ubuntu 24.04 server for the site. Run once, as root, from the provider's console
# or the first SSH session (your SSH key must already be in /root/.ssh/authorized_keys):
#
#   sh server-setup.sh <username>
#
# It: updates the system and keeps installing security updates by itself; creates <username> with
# your SSH key and sudo; turns off password and root sign-in over SSH; opens only ports 22, 80 and
# 443; installs Docker; keeps logs for 30 days (as the privacy policy says); adds swap on small servers.
# Keep this SSH session open until you have signed in as <username> from a second window.
set -eu

user="${1:-}"
if [ -z "$user" ] || [ "$(id -u)" != 0 ]; then
  echo "Usage, as root: sh server-setup.sh <username>"
  exit 1
fi
if ! grep -qE '^(ssh|ecdsa|sk)-' /root/.ssh/authorized_keys 2>/dev/null; then
  echo "No SSH key in /root/.ssh/authorized_keys. Add yours first, or this would lock you out."
  exit 1
fi

echo "== System updates"
export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get -y upgrade
apt-get -y install ca-certificates curl git ufw unattended-upgrades

echo "== Security updates every day, restarting at 05:30 when one needs it"
cat > /etc/apt/apt.conf.d/20auto-upgrades <<'CONF'
APT::Periodic::Update-Package-Lists "1";
APT::Periodic::Unattended-Upgrade "1";
APT::Periodic::AutocleanInterval "7";
CONF
cat > /etc/apt/apt.conf.d/52site-reboot <<'CONF'
Unattended-Upgrade::Automatic-Reboot "true";
Unattended-Upgrade::Automatic-Reboot-Time "05:30";
CONF

echo "== User $user"
if ! id "$user" >/dev/null 2>&1; then
  adduser --disabled-password --gecos "" "$user"
fi
usermod -aG sudo "$user"
install -d -m 700 -o "$user" -g "$user" "/home/$user/.ssh"
install -m 600 -o "$user" -g "$user" /root/.ssh/authorized_keys "/home/$user/.ssh/authorized_keys"
echo "Choose a password for $user (sudo asks for it; SSH sign-in stays key-only):"
passwd "$user"

echo "== SSH: keys only, no root"
cat > /etc/ssh/sshd_config.d/10-site.conf <<'CONF'
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
MaxAuthTries 3
CONF
sshd -t
systemctl reload ssh 2>/dev/null || systemctl restart ssh

echo "== Firewall: SSH, HTTP, HTTPS"
ufw default deny incoming
ufw default allow outgoing
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw --force enable

echo "== Docker"
install -m 0755 -d /etc/apt/keyrings
curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
chmod a+r /etc/apt/keyrings/docker.asc
. /etc/os-release
echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${VERSION_CODENAME} stable" \
  > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get -y install docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
usermod -aG docker "$user"

echo "== Logs: kept 30 days"
mkdir -p /etc/systemd/journald.conf.d
cat > /etc/systemd/journald.conf.d/site.conf <<'CONF'
[Journal]
MaxRetentionSec=30day
SystemMaxUse=1G
CONF
cat > /etc/docker/daemon.json <<'CONF'
{"log-driver": "journald"}
CONF
systemctl restart systemd-journald
systemctl restart docker

# Building the site needs about 2 GB of memory
if [ "$(awk '/MemTotal/ {print $2}' /proc/meminfo)" -lt 3500000 ] && [ ! -f /swapfile ]; then
  echo "== Swap: 2 GB"
  fallocate -l 2G /swapfile
  chmod 600 /swapfile
  mkswap /swapfile
  swapon /swapfile
  echo "/swapfile none swap sw 0 0" >> /etc/fstab
fi

echo
echo "Done. Now, from a second window, check that this works before closing this one:"
echo "  ssh $user@$(hostname -I | awk '{print $1}')"
