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

## AKHQ
UI مدیریت Kafka: دیدن تاپیک، پیام‌ها، کانفیگ ریتنشن، consumer group مربوط به Logstash.

## FTP (vsftpd)
دسترسی از بیرون VM به همان ولوم فایل rsyslog. کاربر `ftpuser`، نوشتن غیرفعال، PASV روی ۳۰۰۰۰–۳۰۰۰۹. `pasv_address` برای کلاینت روی ویندوز `127.0.0.1` است.

## Logstash
مصرف‌کننده Kafka، Grok روی الگوی `myfirsylog : TIMESTAMP hello devops JSON`، پارس JSON تودرتوی `iran.*`، ایندکس روزانه `devops-logs-YYYY.MM.dd`.

## Elasticsearch + ILM
ایندکس و جستجو. سیاست دستی `devops-logs-policy`:

- **hot** از ابتدا، اولویت بالا
- **warm** بعد از ۱ ساعت، readonly
- **cold** بعد از ۳ ساعت (هم‌تراز ریتنشن Kafka)
- **delete** بعد از ۱۲ ساعت

سیاست دوم `devops-logs-rollover-policy` برای سناریوی rollover جداگانه ساخته می‌شود.

## Kibana
Discover روی `devops-logs*` و دو داشبورد نمونه: نرخ لاگ / جمعیت / شهر / شاخص آفتاب.

## Prometheus / Grafana / Blackbox (مازاد)
پروب HTTPS به healthzهای Nginx و پروب HTTP به Kibana/AKHQ/پورتال. داشبورد `DevOps stack probes`.
