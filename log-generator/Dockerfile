FROM python:3.12-slim
LABEL org.opencontainers.image.source="https://github.com/sarahghazavi/DevOps-Task-Summer-1405"
ENV DEBIAN_FRONTEND=noninteractive
RUN apt-get update && apt-get install -y --no-install-recommends \
        bash coreutils gawk netcat-openbsd ca-certificates procps \
    && rm -rf /var/lib/apt/lists/*
COPY generate_logs.sh /usr/local/bin/generate_logs.sh
RUN sed -i 's/\r$//' /usr/local/bin/generate_logs.sh && chmod +x /usr/local/bin/generate_logs.sh
ENV RSYSLOG_HOST=rsyslog RSYSLOG_PORT=5140 LOG_INTERVAL_SEC=3
HEALTHCHECK --interval=30s --timeout=5s --retries=5 CMD pgrep -f generate_logs.sh >/dev/null || exit 1
CMD ["/usr/local/bin/generate_logs.sh"]
