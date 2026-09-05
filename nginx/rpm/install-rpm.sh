#!/usr/bin/env bash
# Install Nginx from distro RPM/DNF on a Linux VM and apply the DevOps task config.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

if command -v dnf >/dev/null 2>&1; then
  sudo dnf -y install nginx httpd-tools openssl
elif command -v yum >/dev/null 2>&1; then
  sudo yum -y install nginx httpd-tools openssl
else
  echo "This script expects RHEL/Rocky/Alma/Fedora (rpm)." >&2
  exit 1
fi

sudo mkdir -p /etc/nginx/conf.d /etc/nginx/ssl /usr/share/nginx/html/local
sudo cp "$ROOT/nginx/nginx.conf" /etc/nginx/nginx.conf
sudo cp "$ROOT/nginx/conf.d/"*.conf /etc/nginx/conf.d/
sudo cp "$ROOT/nginx/conf.d/"*.inc /etc/nginx/conf.d/
sudo cp -r "$ROOT/nginx/html/local/." /usr/share/nginx/html/local/
sudo cp "$ROOT/systemd/nginx-devops.service" /etc/systemd/system/nginx.service.d/override.conf 2>/dev/null || true

NGINX_USER="${NGINX_USER:-devops}"
NGINX_PASSWORD="${NGINX_PASSWORD:-devops1405}"
sudo htpasswd -bc /etc/nginx/.htpasswd "$NGINX_USER" "$NGINX_PASSWORD"

if [[ ! -f /etc/nginx/ssl/server.crt ]]; then
  sudo openssl req -x509 -nodes -days 3650 -newkey rsa:2048 \
    -keyout /etc/nginx/ssl/server.key \
    -out /etc/nginx/ssl/server.crt \
    -subj "/CN=localhost/O=DevOpsTask/C=IR"
fi

sudo nginx -t
sudo systemctl enable --now nginx
sudo systemctl reload nginx
echo "RPM/local nginx is listening on 8090/local and 8008/net (HTTPS)"
