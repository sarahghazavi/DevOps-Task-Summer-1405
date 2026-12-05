# گزارش جامع و راهنمای اجرای تسک دواپس (DevOps Scenario & Data Pipeline)

## Kubernetes Migration (K3s)

The core application stack runs on single-node K3s.

See the [Kubernetes Guide](docs/KUBERNETES.md)
for architecture, deployment and validation.

The original Docker Compose implementation
remains available separately.

---


این پروژه پیاده‌سازی کامل و عملیاتی سناریوهای ارزیابی دواپس شامل سناریوی وب‌سرور Nginx (با الزامات امنیتی و احراز هویت)، سناریوی گردش داده (Data Pipeline) شامل اسکریپت Bash تولید لاگ، سرویس `systemd`، جمع‌آوری با Rsyslog، انتقال به Kafka، مانیتورینگ با AKHQ، اشتراک‌گذاری از طریق FTP، ذخیره‌سازی و تجسم داده‌ها در ELK Stack (Logstash, Elasticsearch, Kibana) و مدیریت چرخه حیات داده‌ها (ILM) می‌باشد.

## 📋 نگاشت الزامات تسک به پیاده‌سازی

| # | الزام تسک در سند PDF | پیاده‌سازی فنی و مکان فایل‌ها |
|---|---|---|
| **۱** | **نصب Nginx به صورت RPM و Local** | • **RPM**: فایل [`nginx/Dockerfile.rpm`](dev-task/nginx/Dockerfile.rpm) بر پایه Rocky Linux با نصب `dnf install nginx` و اسکریپت [`nginx/rpm/install-rpm.sh`](dev-task/nginx/rpm/install-rpm.sh)<br>• **Local**: اسکریپت کامپایل سورس [`nginx/local/install-from-source.sh`](dev-task/nginx/local/install-from-source.sh) |
| **۲** | **نصب Nginx توسط Docker** | سرویس `nginx` در [`docker-compose.yml`](dev-task/docker-compose.yml) مبتنی بر `nginx:1.27-alpine` با کنترل دقیق وابستگی‌ها و TLS |
| **۳** | **کانفیگ پورت 8090 و مسیر `/local`** | در [`nginx/conf.d/local.conf`](dev-task/nginx/conf.d/local.conf): فعال‌سازی TLS/HTTPS، صفحه استاتیک شکیل، و احراز هویت **Basic Authentication** (یوزر/پسورد `devops:devops1405`) |
| **۴** | **کانفیگ پورت 8008 و مسیر `/net`** | در [`nginx/conf.d/net.conf`](dev-task/nginx/conf.d/net.conf): فعال‌سازی TLS/HTTPS و ریدایرکت خودکار `302 Redirect` به `https://www.google.com/` |
| **۵** | **مخفی بودن نسخه Nginx** | تنظیم `server_tokens off;` در فایل [`nginx/nginx.conf`](dev-task/nginx/nginx.conf) و تایید حذف نسخه از هدر `Server` |
| **۶** | **فعال بودن XSS Protection** | تنظیم هدر `X-XSS-Protection: 1; mode=block` در [`nginx/conf.d/security-headers.inc`](dev-task/nginx/conf.d/security-headers.inc) |
| **۷** | **فعال نمودن HTTPS برای درخواست‌ها** | تولید گواهی‌های SSL/TLS اختصاصی و کانفیگ پروتکل‌های امن TLS 1.2/1.3 روی هر دو پورت |
| **۸** | **غیرفعال کردن MIME sniffing** | تنظیم هدر `X-Content-Type-Options: nosniff` در کانفیگ‌های Nginx |
| **۹** | **اسکریپت Bash تولید لاگ `myfirsylog`** | اسکریپت [`log-generator/generate_logs.sh`](dev-task/log-generator/generate_logs.sh) جهت تولید فرمت دقیق لاگ و محاسبات فرمولی (`population`, `men`, `women`, `hOffset`, `vOffset`, `weather`) |
| **۱۰** | **تعریف سرویس لینوکسی Systemd** | فایل سرویس [`systemd/log-generator.service`](dev-task/systemd/log-generator.service) + پلی‌بوک Ansible [`ansible/playbook.yml`](dev-task/ansible/playbook.yml) و کانتینر ایزوله Docker |
| **۱۱** | **کانفیگ Rsyslog (ارسال دوگانه)** | فایل [`rsyslog/rsyslog.conf`](dev-task/rsyslog/rsyslog.conf): دریافت از پورت ۵۱۴۰ TCP، ذخیره در فایل `/var/log/devops/myfirstlog.log` (`omfile`) و ارسال همزمان به Kafka (`omkafka`) |
| **۱۲** | **مانیتورینگ Kafka با AKHQ و ریتنشن ۳ ساعته** | سرویس AKHQ روی پورت `8080` + اعمال تنظیمات `KAFKA_LOG_RETENTION_MS=10800000` (۳ ساعت) در بروکر Kafka و اسکریپت init |
| **۱۳** | **سرویس FTP خارج از VM** | کانتینر FTP (vsftpd) روی پورت `21` و بازه PASV `30000-30009` جهت دسترسی کاربر 외부 به دایرکتوری لاگ‌های rsyslog |
| **۱۴** | **راه اندازی ELK Stack و داشبوردهای Kibana** | خط لوله Logstash (`Kafka` -> `Logstash` -> `Elasticsearch`) و ایجاد خودکار داشبورد نمونه در Kibana روی پورت `5601` |
| **۱۵** | **تنظیم دستی مدیریت دوره زندگی داده‌ها (ILM)** | ساخت سیاست ILM با نام `devops-logs-rollover-policy` در Elasticsearch با ۴ فاز: Hot (Rollover پس از ۱ ساعت یا 512MB)، Warm (۱ ساعت پس از Rollover)، Cold (۳ ساعت پس از Rollover) و Delete (۱۲ ساعت پس از Rollover) |

---

## 🏗️ معماری و جریان گردش داده (Data Pipeline Architecture)

```
                       ┌────────────────────────┐
                       │  Bash Log Generator    │
                       │  (generate_logs.sh)    │
                       └───────────┬────────────┘
                                   │ TCP 5140 (myfirsylog)
                                   ▼
                       ┌────────────────────────┐
                       │        Rsyslog         │
                       └────┬──────────────┬────┘
                            │              │
        (omfile)            │              │ (omkafka)
                            ▼              ▼
┌───────────────────────────────┐      ┌───────────────────────────────┐
│ File: /var/log/devops/...log  │      │          Apache Kafka         │
└───────────────┬───────────────┘      │   (Topic: devops-logs, 3h)    │
                │                      └───────┬───────────────┬───────┘
                │ Volume                       │               │
                ▼                              ▼               ▼
┌───────────────────────────────┐      ┌──────────────┐ ┌──────────────┐
│          FTP Server           │      │  AKHQ UI     │ │   Logstash   │
│ (Port 21 / ftpuser:ftp1405)   │      │ (Port 8080)  │ └──────┬───────┘
└───────────────────────────────┘      └──────────────┘        │
                                                               ▼
                                                       ┌──────────────┐
                                                       │Elasticsearch │
                                                       │ (ILM Policy) │
                                                       └──────┬───────┘
                                                              │
                                                              ▼
                                                       ┌──────────────┐
                                                       │  Kibana UI   │
                                                       │ (Port 5601)  │
                                                       └──────────────┘
```

---

## 🌐 جدول سرویس‌ها، پورت‌ها و اعتبارسنجی (Endpoints & Credentials)

| سرویس | آدرس URL / پورت | اطلاعات ورود (Credentials) | توضیحات |
|---|---|---|---|
| **Nginx Static Local** | `https://localhost:8090/local/` | `devops` / `devops1405` | HTTPS + Basic Auth + Security Headers |
| **Nginx Google Redirect** | `https://localhost:8008/net` | — | HTTPS + 302 Redirect به Google |
| **AKHQ (Kafka UI)** | `http://localhost:8080` | — | مانیتورینگ تاپیک‌ها و پیام‌های کافکا |
| **Kibana (ELK)** | `http://localhost:5601` | `elastic` / `DevOps_ES_1405` | داشبوردها و تجسم لاگ‌ها |
| **Elasticsearch API** | `http://localhost:9200` | `elastic` / `DevOps_ES_1405` | موتور جستجو و سیاست ILM |
| **FTP Server** | `ftp://localhost:21` | `ftpuser` / `ftp1405` | دسترسی به فایل‌های لاگ rsyslog |
| **Ops Portal (پورتال عملیات)** | `http://localhost:8888` | — | پورتال مدیریتی وضعیت استک |
| **Grafana (Monitoring Profile)**| `http://localhost:3000` | `admin` / `devops1405` | مانیتورینگ پروب‌ها (اختیاری) |
| **Prometheus** | `http://localhost:9090` | — | گردآوری متریک‌ها (اختیاری) |

---

## 🚀 راهنمای سریع اجرا و راه‌اندازی (Execution Guide)

### پیش‌نیازها
- **Docker** و **Docker Compose v2** (پیشنهاد می‌شود حافظه Docker حداقل ۶ گیگابایت تنظیم شود).
- **Python 3.10+** (برای اجرای اسکریپت‌های تست خودکار).

### مراحل اجرا (Step-by-Step)

۱. **کلون / ورود به دایرکتوری پروژه:**
   ```bash
   cd dev-task
   ```

۲. **راه‌اندازی کامل استک با Docker Compose:**
   با استفاده از `Makefile`:
   ```bash
   make up
   ```
   یا با دستور مستمر داکر:
   ```bash
   docker compose up -d --build --pull never
   ```
   *(نکته: به دلیل فرآیند راه‌اندازی و Bootstrap اولیه Elasticsearch و Kibana، حدود ۲ الی ۳ دقیقه زمان برای سبز شدن کامل همه Healthcheckها لازم است).*

۳. **بررسی وضعیت کانتینرها:**
   ```bash
   docker compose ps
   ```
   همه کانتینرها باید در وضعیت `running` (و کانتینرهای دارای healthcheck در وضعیت `healthy`) باشند.

---

## 🧪 راهنمای بررسی صحت و تست پذیری (Verification Guide)

برای اطمینان کامل از صحت عملکرد تمامی بخش‌های سناریو، دو روش تست خودکار و بررسی دستی تدارک دیده شده است:

### روش اول: اجرای تست‌های هوشمند و جامع خودکار (Automated E2E Tests)

تست‌های نوشته شده در دایرکتوری `tests/` تمام الزامات امنیتی Nginx، لاگ‌های rsyslog روی FTP، ایندکس لاگ‌ها در Elasticsearch، سیاست ILM، و سرویس‌های Kibana/AKHQ را به صورت خودکار چک می‌کنند.

برای اجرای تست‌ها کافیست دستور زیر را بزنید:
```bash
make test
```
یا مستقیماً با پایتون:
```bash
python tests/test_all.py -v
```

**مواردی که در تست خودکار بررسی می‌شوند:**
1. پاسخ `401 Unauthorized` روی `8090/local` بدون نام کاربری.
2. پاسخ `200 OK` روی `8090/local/` با Basic Auth و صحت هدرهای امنیتی (`nosniff`, `X-XSS-Protection`, عدم نمایش ورژن `Server`).
3. پاسخ `302 Redirect` روی `8008/net` به سمت `https://www.google.com/`.
4. اتصال به FTP، ورود با `ftpuser` و خواندن فایل لاگ `myfirstlog.log` شامل عبارت `myfirsylog` و کلید `tehran`.
5. بررسی وجود سیاست ILM `devops-logs-rollover-policy` با فازهای `hot`, `warm`, `cold`, `delete` در Elasticsearch.
6. بررسی وجود سند لاگ پارس شده در Elasticsearch و تطابق فرمول ریاضی `hOffset = 2 * population`.
7. بررسی در دسترس بودن AKHQ، Ops Portal و Kibana.

---

### روش دوم: بررسی دستی بخش‌های مختلف (Manual Verification Commands)

#### ۱. بررسی Nginx Local (پورت 8090 + HTTPS + Basic Auth):
```bash
# درخواست بدون احراز هویت (باید 401 بدهد):
curl -k -i https://localhost:8090/local/

# درخواست با احراز هویت (باید 200 بدهد و نسخه Nginx نمایش داده نشود):
curl -k -i -u devops:devops1405 https://localhost:8090/local/
```

#### ۲. بررسی Nginx Redirect (پورت 8008 + Google Redirect):
```bash
curl -k -i https://localhost:8008/net
# باید Location: https://www.google.com/ برگرداند.
```

#### ۳. بررسی سرویس FTP و دریافت فایل لاگ:
```bash
curl -u ftpuser:ftp1405 ftp://localhost:21/
curl -u ftpuser:ftp1405 ftp://localhost:21/myfirstlog.log | tail -n 5
```

#### ۴. بررسی موضوعات Kafka در AKHQ:
در مرورگر به آدرس `http://localhost:8080` مراجعه کنید. تاپیک `devops-logs` را مشاهده کنید که مقدار retention آن ۳ ساعت (`10800000ms`) تنظیم شده است.

#### ۵. بررسی Elasticsearch و سیاست ILM:
```bash
curl -u elastic:DevOps_ES_1405 http://localhost:9200/_ilm/policy/devops-logs-rollover-policy | jq .
```

#### ۶. بررسی داده‌های ذخیره شده در Elasticsearch:
```bash
curl -u elastic:DevOps_ES_1405 "http://localhost:9200/devops-logs-*/_search?q=iran.city:tehran&pretty&size=1"
```

---

## 🌟 خلاقیت‌ها و امتیازات مازاد (Bonus Features)

- **ارکستراسیون کامل Docker Compose**: تمام اجزای سناریو (حتی Nginx RPM و FTP و ELK) به صورت کاملاً داکرایز شده با ترتیب وابستگی دقیق و Healthcheck آماده شده‌اند.
- **تست‌های E2E کاملاً خودکار در پایتون**: اسکریپت `tests/test_all.py` صحه‌گذاری تمام مانیفست‌ها و گردش داده را در کمتر از ۱۰ ثانیه انجام می‌دهد.
- **پورتال مدیریتی عملیات (Ops Portal)**: ارائه یک وب‌پورتال روی پورت `8888` جهت مشاهده زنده وضعیت تمام کانتینرها، لینک به Kibana/AKHQ و لاگ‌ها.
- **خط‌لوله مانیتورینگ متمرکز (Prometheus + Grafana + Blackbox Exporter)**: امکان فعال‌سازی مانیتورینگ با `COMPOSE_PROFILES=monitoring` جهت رصد پروب‌های وب و سلامت سرویس‌ها.
- **پلی‌بوک Ansible**: ارائه اسکریپت Ansible در [`ansible/playbook.yml`](dev-task/ansible/playbook.yml) برای راه‌اندازی اسکریپت لاگ‌ساز روی محیط‌های VM سنتی/Bare-metal.
- **تجهیز به CI/CD Workflow**: ساخت فلو اکشن‌های گیت‌هاب در `.github/workflows/ci.yml` جهت بررسی سلامت کدها، Linting و تست‌های خودکار.

---

## 🛑 توقف سرویس‌ها (Shutdown)

برای توقف و پاکسازی سرویس‌ها و ولوم‌ها:
```bash
make down
```
یا:
```bash
docker compose down -v
```
