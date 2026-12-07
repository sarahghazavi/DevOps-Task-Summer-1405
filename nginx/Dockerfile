# Nginx via official Docker image (scenario 1.b)
# RPM install is in Dockerfile.rpm + nginx/rpm/install-rpm.sh
FROM nginx:1.27-alpine
LABEL org.opencontainers.image.source="https://github.com/sarahghazavi/DevOps-Task-Summer-1405"

RUN apk add --no-cache openssl apache2-utils curl && \
    mkdir -p /etc/nginx/ssl /usr/share/nginx/html/local /run && \
    rm -f /etc/nginx/conf.d/default.conf

COPY nginx.conf /etc/nginx/nginx.conf
COPY conf.d/ /etc/nginx/conf.d/
COPY html/ /usr/share/nginx/html/
COPY docker-entrypoint.sh /custom-entrypoint.sh

RUN sed -i 's/\r$//' /custom-entrypoint.sh && chmod +x /custom-entrypoint.sh && \
    htpasswd -bc /etc/nginx/.htpasswd devops devops1405

EXPOSE 8090 8008
HEALTHCHECK --interval=15s --timeout=5s --retries=8 CMD \
    curl -kfsS https://127.0.0.1:8090/healthz >/dev/null && \
    curl -kfsS https://127.0.0.1:8008/healthz >/dev/null || exit 1

ENTRYPOINT ["/custom-entrypoint.sh"]
