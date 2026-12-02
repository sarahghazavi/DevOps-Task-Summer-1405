#!/usr/bin/env bash
# Install Nginx from RPM packages on Rocky Linux 9.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

SUDO=()
if [[ $EUID -ne 0 ]]; then
    SUDO=(sudo)
fi

if ! command -v dnf >/dev/null 2>&1; then
    echo "An RPM-based distribution with DNF is required." >&2
    exit 1
fi

echo "===== ENABLE NGINX APPSTREAM ====="

"${SUDO[@]}" dnf -y module enable nginx:1.26

echo "===== INSTALL RPM PACKAGES ====="

"${SUDO[@]}" dnf -y install \
    nginx httpd-tools openssl

if ! command -v curl >/dev/null 2>&1; then
    "${SUDO[@]}" dnf -y install curl
fi

echo "===== INSTALL CONFIGURATION ====="

"${SUDO[@]}" mkdir -p \
    /etc/nginx/conf.d \
    /etc/nginx/ssl \
    /usr/share/nginx/html/local \
    /var/log/nginx

"${SUDO[@]}" cp \
    "$ROOT/nginx/nginx.conf" \
    /etc/nginx/nginx.conf

"${SUDO[@]}" cp \
    "$ROOT/nginx/conf.d/"*.conf \
    "$ROOT/nginx/conf.d/"*.inc \
    /etc/nginx/conf.d/

"${SUDO[@]}" cp -r \
    "$ROOT/nginx/html/local/." \
    /usr/share/nginx/html/local/

echo "===== RPM PACKAGE VERSIONS ====="

rpm -q nginx nginx-core httpd-tools
nginx -V

# Docker builds install packages and configuration only.
# Authentication and TLS are configured by the entrypoint.
if [[ "${NGINX_INSTALL_ONLY:-0}" == "1" ]]; then
    exit 0
fi

NGINX_USER="${NGINX_USER:-devops}"
NGINX_PASSWORD="${NGINX_PASSWORD:-devops1405}"

echo "===== CONFIGURE BASIC AUTH ====="

printf '%s\n' "$NGINX_PASSWORD" |
    "${SUDO[@]}" htpasswd -ic \
        /etc/nginx/.htpasswd "$NGINX_USER"

"${SUDO[@]}" chown root:nginx /etc/nginx/.htpasswd
"${SUDO[@]}" chmod 640 /etc/nginx/.htpasswd

echo "===== CONFIGURE TLS ====="

if [[ ! -s /etc/nginx/ssl/server.crt ||
      ! -s /etc/nginx/ssl/server.key ]]; then

    "${SUDO[@]}" openssl req -x509 -nodes \
        -days 365 -newkey rsa:2048 \
        -keyout /etc/nginx/ssl/server.key \
        -out /etc/nginx/ssl/server.crt \
        -subj "/CN=localhost/O=DevOpsTask/C=IR" \
        -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
fi

"${SUDO[@]}" chmod 600 /etc/nginx/ssl/server.key

echo "===== VALIDATE CONFIGURATION ====="

"${SUDO[@]}" nginx -t

echo "===== START RPM NGINX SERVICE ====="

"${SUDO[@]}" systemctl enable nginx
"${SUDO[@]}" systemctl restart nginx

systemctl is-active nginx
