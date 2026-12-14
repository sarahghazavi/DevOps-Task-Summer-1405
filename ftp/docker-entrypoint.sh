#!/bin/bash
set -euo pipefail

FTP_USER="${FTP_USER:-ftpuser}"
FTP_PASSWORD="${FTP_PASSWORD:?FTP_PASSWORD must be set}"
PASV_ADDR="${FTP_PASV_ADDRESS:-127.0.0.1}"

sed -i "s/^pasv_address=.*/pasv_address=${PASV_ADDR}/" /etc/vsftpd.conf

if ! id "$FTP_USER" >/dev/null 2>&1; then
  useradd -m -d /home/ftpuser -s /bin/bash "$FTP_USER"
fi
echo "${FTP_USER}:${FTP_PASSWORD}" | chpasswd
mkdir -p /var/ftp /var/run/vsftpd/empty /home/ftpuser
chmod 755 /var/ftp 2>/dev/null || true

exec /usr/sbin/vsftpd /etc/vsftpd.conf
