#!/usr/bin/env bash
# Compile and install Nginx from source (local/non-RPM path).
set -euo pipefail
PREFIX=/usr/local/nginx
VER="${NGINX_SRC_VERSION:-1.26.2}"
WORKDIR="${TMPDIR:-/tmp}/nginx-src"

sudo mkdir -p "$WORKDIR" /usr/local/nginx
cd "$WORKDIR"
if command -v dnf >/dev/null; then
  sudo dnf -y install gcc make pcre-devel zlib-devel openssl-devel wget tar
elif command -v apt-get >/dev/null; then
  sudo apt-get update
  sudo apt-get install -y build-essential libpcre3-dev zlib1g-dev libssl-dev wget tar
fi

wget -q "https://nginx.org/download/nginx-${VER}.tar.gz"
tar xf "nginx-${VER}.tar.gz"
cd "nginx-${VER}"
./configure --prefix="$PREFIX" --with-http_ssl_module --with-http_v2_module --without-http_autoindex_module
make -j"$(nproc)"
sudo make install

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
sudo cp "$ROOT/nginx/nginx.conf" "$PREFIX/conf/nginx.conf"
sudo mkdir -p "$PREFIX/conf/conf.d" "$PREFIX/html/local" "$PREFIX/conf/ssl"
sudo cp "$ROOT/nginx/conf.d/"* "$PREFIX/conf/conf.d/"
sudo cp -r "$ROOT/nginx/html/local/." "$PREFIX/html/local/"
sudo cp "$ROOT/systemd/nginx-local.service" /etc/systemd/system/nginx-local.service
sudo systemctl daemon-reload
sudo systemctl enable --now nginx-local
echo "Source-built nginx installed at $PREFIX"
