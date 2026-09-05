#!/bin/sh
set -eu

SSL_DIR=/etc/nginx/ssl
mkdir -p "$SSL_DIR" /var/log/nginx /run

if [ ! -f "$SSL_DIR/server.crt" ] || [ ! -f "$SSL_DIR/server.key" ]; then
  echo "[nginx] generating self-signed TLS certificate"
  openssl req -x509 -nodes -days 3650 -newkey rsa:2048 \
    -keyout "$SSL_DIR/server.key" \
    -out "$SSL_DIR/server.crt" \
    -subj "/CN=localhost/O=DevOpsTask/C=IR" \
    -addext "subjectAltName=DNS:localhost,DNS:nginx,IP:127.0.0.1"
fi

if [ -n "${NGINX_USER:-}" ] && [ -n "${NGINX_PASSWORD:-}" ]; then
  htpasswd -bc /etc/nginx/.htpasswd "$NGINX_USER" "$NGINX_PASSWORD"
  echo "[nginx] basic auth user '${NGINX_USER}' ready"
fi

if [ "$#" -gt 0 ]; then
  exec "$@"
fi

nginx -t
exec nginx -g 'daemon off;'
