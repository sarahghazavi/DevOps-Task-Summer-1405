# مطالعه سرویس‌ها (الزام پیوست تسک)

## Nginx
Reverse proxy / وب‌سرور. در این سناریو دو `server` جدا روی پورت‌های ۸۰۹۰ و ۸۰۰۸ با TLS، Basic Auth فقط برای `/local`، و `return 302` برای `/net`. `server_tokens off` ورژن را از هدر `Server` حذف می‌کند. هدرهای `X-XSS-Protection` و `X-Content-Type-Options: nosniff` مطابق نکات امنیتی تسک تنظیم شده‌اند.

نصب RPM: پکیج AppStream راکی‌لینوکس داخل Docker. نصب local: کامپایل از سورس با `http_ssl_module` و `http_v2_module`.

## اسکریپت Bash / systemd
ژنراتور لاگ با `generate_logs.sh` روی TCP به rsyslog می‌نویسد. یونیت systemd آن را بعد از شبکه ری‌استارت می‌کند؛ معادل Docker آن `restart: unless-stopped` است.

## Rsyslog
جمع‌کننده لاگ. ماژول `imptcp` روی پورت ۵۱۴۰ گوش می‌دهد (پورت لوکال تسک). خروجی اول `omfile` به `/var/log/devops/myfirstlog.log`، خروجی دوم `omkafka` به تاپیک `devops-logs`. صف دیسکی برای Retry وقتی Kafka لحظه‌ای در دسترس نیست.

## Kafka
بافری بین جمع‌آوری و ELK. حالت KRaft (بدون ZooKeeper). ریتنشن تاپیک `10800000` میلی‌ثانیه = ۳ ساعت. سه پارتیشن برای موازی‌سازی مصرف Logstash.

### Kafka Persistent Storage

- Named volume: `kafka-data`
- Data directory: `/var/lib/kafka/data`
- KRaft metadata and consumer offsets share the persistent volume.
- Existing broker data was migrated without resetting the cluster ID,
  topic ID or committed consumer offsets.
- Topic retention remains 3 hours.
- Storage persistence does not provide replication or high availability.


## AKHQ

Kafka management and monitoring UI.

Optional security configuration: `compose.akhq-security.yml`.

- Authentication: Basic Auth.
- Anonymous group: no-roles.
- Authenticated user: devops-reader.
- Authorization group: reader.
- Password hash and JWT signing secret are stored in the local `.env`.
- The `.env` file is excluded from Git and uses permissions 600.
- Anonymous API access returns HTTP 401.
- Authenticated topic access returns HTTP 200.
- Reader topic deletion returns HTTP 403.

The base Compose configuration does not enable this security override.
AKHQ uses HTTP, and direct Kafka access is not protected by AKHQ RBAC.

## FTP (vsftpd)

- Authenticated user access only.
- Anonymous login disabled.
- Uploads rejected by vsftpd.
- Shared rsyslog volume mounted read-only.
- Passive ports: 30000-30009.
- Set FTP_PASV_ADDRESS to the reachable Docker host IP.
- Current VMware lab address: 192.168.50.129.
- Localhost-only installations may use 127.0.0.1.

FTP login, download, anonymous login rejection and upload rejection
were validated.

## Lab Security Limitations

This project is an educational, isolated lab, not a production deployment.

- Default demonstration credentials must not be used in production.
- FTP, Kafka and internal ELK connections are unencrypted.
- AKHQ authentication does not secure direct broker connections.
- Nginx uses self-signed TLS certificates.
- Single-node storage does not provide high availability.
- Secrets require appropriate management in the Kubernetes deployment.

## Logstash
مصرف‌کننده Kafka، پردازش Grok و JSON تودرتوی iran.*.
نوشتن داده‌ها از طریق Write Alias ثابت `devops-logs-write` انجام می‌شود.

## Elasticsearch + ILM

سیاست فعال: `devops-logs-rollover-policy`

- Hot: Rollover after 1h or 512MB primary shard size.
- Warm: 1h after rollover, read-only.
- Cold: 3h after rollover.
- Delete: 12h after rollover.

Initial index: `devops-logs-000001`.
Elasticsearch automatically manages the write alias and subsequent indices.
Logstash does not manage ILM or index templates.

Warm and cold are logical lifecycle phases in this single-node lab.

The legacy daily index from the initial runtime audit is retained
outside ILM as historical validation evidence.

## Kibana
Discover روی `devops-logs*` و دو داشبورد نمونه: نرخ لاگ / جمعیت / شهر / شاخص آفتاب.

## Prometheus / Grafana / Blackbox (مازاد)
پروب HTTPS به healthzهای Nginx و پروب HTTP به Kibana/AKHQ/پورتال. داشبورد `DevOps stack probes`.
