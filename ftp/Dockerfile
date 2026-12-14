FROM python:3.12-slim
LABEL org.opencontainers.image.source="https://github.com/sarahghazavi/DevOps-Task-Summer-1405"
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        vsftpd openssl ca-certificates tini \
    && rm -rf /var/lib/apt/lists/* \
    && mkdir -p /var/run/vsftpd/empty /var/ftp
COPY vsftpd.conf /etc/vsftpd.conf
COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN sed -i 's/\r$//' /etc/vsftpd.conf /docker-entrypoint.sh && chmod +x /docker-entrypoint.sh
EXPOSE 21 30000-30009
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["/docker-entrypoint.sh"]
