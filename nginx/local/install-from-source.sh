#!/usr/bin/env bash
# Compile and install Nginx from source.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PREFIX=/usr/local/nginx
VER="${NGINX_SRC_VERSION:-1.26.2}"

LOCAL_PORT="${NGINX_LOCAL_PORT:-8090}"
NET_PORT="${NGINX_NET_PORT:-8008}"
BIND="${NGINX_BIND_ADDRESS:-0.0.0.0}"

NGINX_USER="${NGINX_USER:-devops}"
NGINX_PASSWORD="${NGINX_PASSWORD:-devops1405}"

echo "===== INSTALL BUILD DEPENDENCIES ====="

if command -v apt-get >/dev/null; then
    sudo apt-get -o Acquire::ForceIPv4=true install -y \
        build-essential libpcre2-dev \
        zlib1g-dev libssl-dev \
        curl tar openssl apache2-utils
elif command -v dnf >/dev/null; then
    sudo dnf -y install \
        gcc make pcre2-devel zlib-devel \
        openssl-devel curl tar openssl httpd-tools
else
    echo "Unsupported package manager" >&2
    exit 1
fi

echo "===== CREATE SYSTEM USER ====="

getent group nginx >/dev/null ||
    sudo groupadd --system nginx

id -u nginx >/dev/null 2>&1 ||
    sudo useradd --system \
        --gid nginx --no-create-home \
        --shell /usr/sbin/nologin nginx

WORKDIR="$(mktemp -d)"
trap 'rm -rf -- "$WORKDIR"' EXIT

cd "$WORKDIR"

echo "===== DOWNLOAD SOURCE ====="

curl -fSL --max-time 120 \
    "https://nginx.org/download/nginx-${VER}.tar.gz" \
    -o "nginx-${VER}.tar.gz"

tar -xzf "nginx-${VER}.tar.gz"
cd "nginx-${VER}"

echo "===== CONFIGURE NGINX ====="

./configure \
    --prefix="$PREFIX" \
    --with-http_ssl_module \
    --with-http_v2_module \
    --without-http_autoindex_module

echo "===== COMPILE NGINX ====="

make -j2

echo "===== INSTALL NGINX ====="

sudo make install

sudo install -d -m 755 \
    "$PREFIX/conf/conf.d" \
    "$PREFIX/conf/ssl" \
    "$PREFIX/html/local" \
    "$PREFIX/logs"

sudo cp "$ROOT/nginx/nginx.conf" \
    "$PREFIX/conf/nginx.conf"

sudo cp "$ROOT/nginx/conf.d/"* \
    "$PREFIX/conf/conf.d/"

sudo cp -r "$ROOT/nginx/html/local/." \
    "$PREFIX/html/local/"

echo "===== ADAPT CONFIGURATION PATHS ====="

sudo sed -i \
    -e "s|/etc/nginx|$PREFIX/conf|g" \
    -e "s|/usr/share/nginx/html|$PREFIX/html|g" \
    -e "s|/var/log/nginx|$PREFIX/logs|g" \
    -e "s|/run/nginx.pid|$PREFIX/logs/nginx.pid|g" \
    "$PREFIX/conf/nginx.conf" \
    "$PREFIX/conf/conf.d/"*.conf \
    "$PREFIX/conf/conf.d/"*.inc

sudo sed -i \
    "s|listen 8090 ssl;|listen ${BIND}:${LOCAL_PORT} ssl;|" \
    "$PREFIX/conf/conf.d/local.conf"

sudo sed -i \
    "s|listen 8008 ssl;|listen ${BIND}:${NET_PORT} ssl;|" \
    "$PREFIX/conf/conf.d/net.conf"

echo "===== CONFIGURE BASIC AUTH ====="

printf '%s\n' "$NGINX_PASSWORD" |
    sudo htpasswd -ic "$PREFIX/conf/.htpasswd" "$NGINX_USER"

sudo chown root:nginx "$PREFIX/conf/.htpasswd"
sudo chmod 640 "$PREFIX/conf/.htpasswd"

echo "===== CONFIGURE TLS ====="

if [[ ! -s "$PREFIX/conf/ssl/server.crt" ||
      ! -s "$PREFIX/conf/ssl/server.key" ]]; then

    sudo openssl req -x509 -nodes \
        -days 365 -newkey rsa:2048 \
        -keyout "$PREFIX/conf/ssl/server.key" \
        -out "$PREFIX/conf/ssl/server.crt" \
        -subj "/CN=localhost/O=DevOpsTask/C=IR" \
        -addext "subjectAltName=DNS:localhost,IP:127.0.0.1"
fi

sudo chmod 600 "$PREFIX/conf/ssl/server.key"

echo "===== VALIDATE CONFIGURATION ====="

sudo "$PREFIX/sbin/nginx" -t

echo "===== INSTALL SYSTEMD SERVICE ====="

sudo install -m 644 \
    "$ROOT/systemd/nginx-local.service" \
    /etc/systemd/system/nginx-local.service

sudo systemctl daemon-reload
sudo systemctl enable nginx-local
sudo systemctl restart nginx-local

echo "===== INSTALLATION COMPLETED ====="

sudo "$PREFIX/sbin/nginx" -V
systemctl is-active nginx-local
