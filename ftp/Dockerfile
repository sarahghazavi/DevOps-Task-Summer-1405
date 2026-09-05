FROM python:3.12-slim
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        vsftpd openssl ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/run/vsftpd/empty /var/ftp
COPY vsftpd.conf /etc/vsftpd.conf
COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN sed -i 's/\r$//' /etc/vsftpd.conf /docker-entrypoint.sh && chmod +x /docker-entrypoint.sh
EXPOSE 21 30000-30009
CMD ["/docker-entrypoint.sh"]
