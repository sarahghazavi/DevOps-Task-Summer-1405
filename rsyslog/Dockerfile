FROM python:3.12-slim
LABEL org.opencontainers.image.source="https://github.com/sarahghazavi/DevOps-Task-Summer-1405"
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        rsyslog rsyslog-kafka ca-certificates netcat-openbsd \
    && rm -rf /var/lib/apt/lists/* \
    && rm -f /etc/rsyslog.d/* \
    && mkdir -p /var/log/devops /var/spool/rsyslog
COPY rsyslog.conf /etc/rsyslog.conf
RUN sed -i 's/\r$//' /etc/rsyslog.conf
EXPOSE 5140
HEALTHCHECK --interval=10s --timeout=5s --retries=10 CMD nc -z 127.0.0.1 5140 || exit 1
CMD ["rsyslogd", "-n", "-f", "/etc/rsyslog.conf"]
