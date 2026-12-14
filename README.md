# DevOps Project - Kubernetes & GitOps

A DevOps project implementing a containerized web server
and an end-to-end log processing pipeline, deployed on Kubernetes
and managed through automated CI/CD and GitOps.

## Overview

The project covers:

- Nginx installation using source compilation, RPM packages and Docker.
- HTTPS, Basic Authentication and HTTP security headers.
- Synthetic log generation and collection using Bash and Rsyslog.
- Kafka-based message streaming and topic retention.
- Read-only FTP access to collected log files.
- Log processing, indexing and visualization using the ELK Stack.
- Elasticsearch Index Lifecycle Management (ILM).
- Kubernetes deployment using K3s and Kustomize.
- Automated image building and publishing using GitHub Actions and GHCR.
- Continuous delivery, self-healing and rollback using Argo CD.

## Architecture

### Application Architecture

```mermaid
flowchart TD
    Client[Client] --> Nginx[Nginx]
    Generator[Log Generator] -->|TCP 5140| Rsyslog
    Rsyslog --> Logs[(Persistent Log Files)]
    Logs --> FTP[FTP Server]
    Rsyslog --> Kafka[Apache Kafka]
    Kafka --> AKHQ
    Kafka --> Logstash
    Logstash --> Elasticsearch[(Elasticsearch)]
    Elasticsearch --> Kibana
    Elasticsearch --> ILM[Index Lifecycle Management]
```

The log generator produces a structured event every three seconds.
Rsyslog writes incoming events to persistent storage and forwards them
to Kafka. Logstash consumes Kafka messages, extracts structured fields
and indexes documents in Elasticsearch. Kibana provides dashboards,
while AKHQ provides access to Kafka topics and consumer groups.

### CI/CD and GitOps Architecture

```mermaid
flowchart TD
    Developer -->|Git Push| GitHub[GitHub Repository]
    GitHub --> CI[GitHub Actions]
    CI --> Tests[Validation and Smoke Tests]
    Tests --> Build[Validated Container Images]
    Build --> GHCR[GitHub Container Registry]
    GHCR --> Promotion[Image Promotion Job]
    Promotion -->|Commit Image Digests| GitHub
    GitHub --> ArgoCD[Argo CD]
    ArgoCD -->|Automatic Sync| K3s[K3s Cluster]
    GHCR -->|Image Pull| K3s
```

Git is the source of truth for the desired Kubernetes configuration.
GitHub Actions builds and publishes validated images, while Argo CD
reconciles the cluster with the manifests stored in the repository.

The CI runner does not require direct access to the Kubernetes API.

## Technology Stack

| Component | Technology |
|---|---|
| Web server | Nginx 1.27 |
| Log generation | Bash |
| Log collection | Rsyslog |
| Message broker | Apache Kafka 3.8.0, KRaft mode |
| Kafka interface | AKHQ 0.25.1 |
| File transfer | vsftpd |
| Data processing | Logstash 8.15.3 |
| Data storage | Elasticsearch 8.15.3 |
| Visualization | Kibana 8.15.3 |
| Containerization | Docker and Docker Compose |
| Orchestration | K3s / Kubernetes |
| Container runtime | containerd |
| Manifest management | Kustomize |
| Continuous integration | GitHub Actions |
| Container registry | GHCR |
| GitOps controller | Argo CD 3.6.3 |
| Automation | Bash, Python and systemd |

## Repository Structure

```text
.
├── .github/workflows/       CI/CD workflow
├── akhq/                    Kafka interface configuration
├── elk/                     Elasticsearch, Logstash and Kibana
├── ftp/                     FTP image and configuration
├── gitops/                  Argo CD and image promotion automation
├── k8s/                     Consolidated Kubernetes manifests
├── log-generator/           Synthetic log generator
├── nginx/                   Nginx and installation workflows
├── rsyslog/                 Log collection and forwarding
├── scripts/                 Operational and initialization scripts
├── systemd/                 Native Linux service definitions
├── tests/                   Unit and integration tests
├── compose.akhq-security.yml
├── docker-compose.yml
├── kustomization.yaml
└── README.md
```

## Service Endpoints

The reference deployment runs on a single Ubuntu VM with K3s. (Replace `<node-ip>` with the address of the Kubernetes node)

| Service | Endpoint | Access |
|---|---|---|
| Nginx Local Zone | `https://<node-ip>:8090/local/` | Basic Authentication |
| Nginx redirect | `https://<node-ip>:8008/net` | HTTP 302 redirect |
| FTP | `ftp://<node-ip>:21` | Authenticated, read-only |
| AKHQ | `http://<node-ip>:8080` | Reader authentication |
| Kibana | `http://<node-ip>:5601` | Authenticated |
| Kafka | `kafka:9092` | Internal |
| Elasticsearch | `elasticsearch:9200` | Internal |
| Rsyslog | `rsyslog:5140` | Internal |

K3s ServiceLB provides external access to Nginx, FTP, AKHQ and Kibana.

Passive FTP uses TCP ports 30000–30009.

Argo CD is accessed through local port forwarding rather than an
externally exposed LoadBalancer.

## Running with Docker Compose

Docker Compose provides an alternative to the Kubernetes deployment.

### Prerequisites

- Docker Engine and Docker Compose v2.
- Sufficient memory and disk space for Kafka and the ELK Stack.
- Access to the required container registries.
- Elasticsearch-compatible kernel settings.

Clone the repository and prepare the local environment file:

```bash
git clone https://github.com/sarahghazavi/DevOps-Task-Summer-1405.git
cd DevOps-Task-Summer-1405
cp -n .env.example .env
chmod 600 .env
```

Set `FTP_PASSWORD` to a unique random password in `.env` before running Docker Compose.
No default FTP password is provided.

Review the environment variables before starting the services.
The example credentials are intended only for disposable local
development environments.

Configure `FTP_PASV_ADDRESS` according to the host address used
by FTP clients.

For authenticated AKHQ access, generate the SHA-256 password hash
and a random JWT secret locally:

```bash
python3 - <<'PY'
import getpass
import hashlib
import secrets
from pathlib import Path

p = Path(".env")
lines = p.read_text().splitlines()

password = getpass.getpass("AKHQ reader password: ")
if not password:
    raise SystemExit("Password must not be empty")

values = {
    "AKHQ_READER_PASSWORD_SHA256":
        hashlib.sha256(password.encode()).hexdigest(),
    "AKHQ_JWT_SECRET": secrets.token_hex(32),
}

lines = [
    line for line in lines
    if line.split("=", 1)[0] not in values
]

lines.extend(f"{key}={value}" for key, value in values.items())
p.write_text("\n".join(lines) + "\n")
p.chmod(0o600)
PY
```

Start the secured Compose deployment:

```bash
docker compose \
  -f docker-compose.yml \
  -f compose.akhq-security.yml \
  up -d --build
```

Inspect the deployment:

```bash
docker compose ps -a
docker compose logs --tail=50
```

Stop the deployment while retaining persistent data:

```bash
docker compose \
  -f docker-compose.yml \
  -f compose.akhq-security.yml \
  down
```

Do not use `docker compose down -v` unless permanent deletion of
the Compose volumes is intended.

Compose and Kubernetes are alternative deployment modes. Running both
on the same node may result in port conflicts and resource contention.

## Kubernetes Deployment

### Reference Environment

| Resource | Configuration |
|---|---|
| Operating system | Ubuntu 24.04 LTS |
| Kubernetes | Single-node K3s |
| CPU | 4 vCPU |
| Memory | 8 GB |
| Virtual disk | 80 GB |
| Network | Flannel VXLAN |
| Storage class | local-path |
| Application namespace | devops |
| GitOps namespace | argocd |

The reference environment uses K3s with Secret encryption enabled
and Traefik disabled.

The Elasticsearch host setting `vm.max_map_count` is configured
to 1048576.

### Kubernetes Resources

The application is defined using ten consolidated manifest files
and a root Kustomization.

| Resource | Count |
|---|---:|
| Namespace | 1 |
| Deployments | 7 |
| StatefulSets | 2 |
| Services | 9 |
| Initialization Jobs | 3 |
| Generated ConfigMaps | 3 |
| Explicit PersistentVolumeClaims | 3 |
| Total rendered resources | 28 |

Two additional PVCs are created by the Kafka and Elasticsearch
StatefulSet volume claim templates.

Five application Secrets are managed separately from Git.

### Persistent Storage

| PVC | Requested Capacity | Purpose |
|---|---:|---|
| data-kafka-0 | 2 GiB | Kafka data and KRaft metadata |
| data-elasticsearch-0 | 10 GiB | Elasticsearch indices and metadata |
| rsyslog-logs | 2 GiB | Collected log files |
| rsyslog-spool | 1 GiB | Disk-assisted forwarding queue |
| nginx-ssl | 128 MiB | TLS certificate and private key |

The FTP deployment mounts the Rsyslog log volume as read-only.

### Initial Setup

Before deploying, ensure that:

- K3s is installed and the node is Ready.
- The local-path StorageClass is available.
- Required third-party images can be pulled or are preloaded.
- The node IP and FTP passive address match the target environment.
- A shared lab administrator password is available.

The reference lab used locally imported third-party images where
direct upstream registry access was restricted.

Update the environment-specific `FTP_PASV_ADDRESS` in
`kustomization.yaml` before deployment to a different node.

Create the namespace and provision the Secrets:

```bash
kubectl apply -f k8s/namespace.yaml
python3 scripts/create-k8s-secrets.py
```

The Secret provisioning script stores credentials locally at:

```text
~/projects/lab-config/k8s-credentials.json
```

The credential file uses restrictive permissions and must never
be committed to Git. Existing credentials are reused on subsequent
runs.

Render and validate the application manifests:

```bash
kubectl kustomize . > /tmp/devops-manifests.yaml
```

For an initial manual deployment:

```bash
kubectl apply -k .
```

Inspect the resources:

```bash
kubectl -n devops get deploy,sts,job,pods
kubectl -n devops get svc,pvc
```

After GitOps adoption, modify the manifests in Git instead of
manually applying application changes to the cluster.

## Kafka Configuration

Kafka runs as a single-node StatefulSet in KRaft mode.

| Setting | Value |
|---|---|
| Topic | devops-logs |
| Partitions | 3 |
| Replication factor | 1 |
| Message retention | 3 hours |
| Segment size | 64 MiB |
| Segment time | 1 hour |
| Consumer group | logstash-devops |

The Kafka initialization Job creates the topic if it does not exist.

Existing topic configurations are not automatically reconciled by
the initialization script.

Retention is enforced at segment level and is not an exact
per-message expiration deadline.

## Elasticsearch and ILM

Logstash processes incoming messages using Grok, JSON, date and
mutate filters.

Documents are indexed through the `devops-logs-write` alias.

The active lifecycle policy is:

`devops-logs-rollover-policy`

| Phase | Configuration |
|---|---|
| Hot | Rollover after 1 hour or 512 MiB primary shard size |
| Warm | Read-only after 1 hour |
| Cold | Lower index priority after 3 hours |
| Delete | Delete after 12 hours |

The post-rollover phase ages are measured from rollover.

The bootstrap program configures users, roles, index templates,
lifecycle policies, aliases and the initial write index.

Kibana includes one data view, five visualizations and two dashboards.

## Continuous Integration

The GitHub Actions workflow is defined in:

`.github/workflows/ci.yml`

The validation job performs:

1. Python unit testing.
2. Docker Compose configuration validation.
3. Kubernetes manifest rendering.
4. Building the five custom container images.
5. Nginx configuration validation.
6. Nginx authentication and redirect smoke tests.
7. Rsyslog file output verification.
8. Kafka message flow verification.
9. Image publishing to GHCR on the configured deployment branch.
10. Cleanup of the temporary runner environment.

The workflow uses separate permissions for validation, publishing
and Git-based promotion.

Full ELK runtime testing is performed in the lab rather than in
the current CI smoke test.

## Container Images

The custom images are published to GitHub Container Registry:

| Component | Package |
|---|---|
| Nginx | devops-task-summer-1405-nginx |
| Rsyslog | devops-task-summer-1405-rsyslog |
| Log Generator | devops-task-summer-1405-log-generator |
| FTP | devops-task-summer-1405-ftp |
| ELK Setup | devops-task-summer-1405-elk-setup |

Registry namespace:

```text
ghcr.io/sarahghazavi/
```

Published images use Git commit SHA tags for traceability.
Kubernetes deployments reference immutable image digests rather
than mutable tags.

The ELK Setup image is shared by the Elasticsearch and Kibana
initialization Jobs.

## GitOps with Argo CD

The declarative Application configuration is located at:

`gitops/application.yaml`

Argo CD tracks the configured Git deployment branch and renders
the root Kustomization.

### Installation

For a fresh lab without Argo CD:

```bash
kubectl create namespace argocd

kubectl apply -n argocd --server-side \
  -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.6.3/manifests/install.yaml
```

After the Argo CD components are ready and application Secrets
have been provisioned:

```bash
kubectl apply -f gitops/application.yaml
```

Check the Application status:

```bash
kubectl -n argocd get application devops -o wide
```

Access the Argo CD interface locally:

```bash
kubectl -n argocd port-forward \
  svc/argocd-server 18443:443 --address 127.0.0.1
```

Open `https://localhost:18443` on the machine running the port
forward, or use an SSH tunnel from a remote workstation.

### Synchronization Policy

| Capability | Status |
|---|---|
| Automated synchronization | Enabled |
| Self-healing | Enabled |
| Automatic pruning | Disabled |
| Empty application synchronization | Disabled |

Automatic pruning is intentionally disabled to reduce accidental
resource deletion in the educational environment.

### Automatic Image Promotion

The promotion job executes `gitops/promote-images.py` after
successful validation and image publishing.

The file `gitops/image-sources.json` tracks the source directory
tree hashes associated with deployed custom images.

When a supported application source directory changes:

1. CI builds and tests the images.
2. The images are published to GHCR.
3. The promotion job detects changed source trees.
4. Relevant image digests are updated in `kustomization.yaml`.
5. The GitHub Actions bot commits the updated desired state.
6. Argo CD detects the commit and synchronizes the application.

Only changed deployment images are promoted automatically.

ELK initialization image updates require controlled manual
promotion because completed Kubernetes Job templates are immutable.

Changes outside the tracked source directories, including external
build configuration and upstream base image updates, may also require
manual promotion.

### Rollback

Application rollback is performed through Git by restoring the
previous validated source state and image digest.

The rollback commit is automatically synchronized by Argo CD.

This restores the application version, not database contents
or historical messages.

## Native Nginx Installation

The project also provides installation workflows outside Kubernetes.

### Source Compilation

```bash
bash nginx/local/install-from-source.sh
```

### RPM Package Installation

On a compatible RPM-based Linux system:

```bash
bash nginx/rpm/install-rpm.sh
```

The RPM workflow can also be exercised in a Rocky Linux container:

```bash
docker build \
  -f nginx/Dockerfile.rpm \
  -t nginx-devops-rpm:lab \
  nginx/
```

The native installation scripts configure Nginx and may enable or
restart systemd services. Use a separate test environment to avoid
conflicts with existing web servers.

The RPM workflow installs distribution packages; it does not build
a custom RPM package.

## Testing

Run the log format unit test:

```bash
python3 tests/test_log_format.py -v
```

Additional Compose-oriented integration tests are provided in:

- `tests/test_all.py`
- `tests/live_verify.py`

These integration tests assume the local Compose environment and
its corresponding lab credentials. They are not Kubernetes-native
verification scripts.

Set the `FTP_PASSWORD` environment variable to the same password configured for Compose before running these tests. Set `FTP_USER` as well if using a non-default username.

## Validation Results

The following capabilities were verified in the reference lab.

| Check | Result |
|---|---|
| Nginx authentication and security headers | Passed |
| Nginx HTTPS and Google redirect | Passed |
| Fresh structured log generation | Passed |
| Rsyslog file output | Passed |
| Kafka topic and retention configuration | Passed |
| Logstash consumer lag at final inspection | Zero |
| FTP authentication and file retrieval | Passed |
| Anonymous FTP and upload rejection | Passed |
| Matching fresh event in Elasticsearch | Passed |
| Elasticsearch cluster health | Green |
| Automatic ILM rollover | Passed |
| Kibana dashboards and visualizations | Passed |
| AKHQ reader authentication | Passed |
| Kubernetes application workloads | 9/9 Ready |
| Initialization Jobs | 3/3 Complete |
| PVC preservation during GitOps deployment | 5/5 |
| Argo CD components | 7/7 Ready |
| Automated image promotion | Passed |
| Automatic GitOps deployment | Passed |
| Configuration drift recovery | Passed |
| Git-based image rollback | Passed |

The automated deployment test modified only the Nginx static page.
GitHub Actions built and published the new image, committed its
digest and triggered automatic Argo CD synchronization.

Only the Nginx Pod was replaced.

The self-healing test introduced configuration drift in a ConfigMap.
Argo CD restored the desired value without replacing application Pods.

The rollback test restored the exact previous Nginx image digest.
All existing PVC identities and unrelated Pod identities were preserved.

## Runtime Incident and Recovery

On December 8, 2026, following a VM reboot, the Nginx
container entered CrashLoopBackOff with an exec format error.

Investigation confirmed:

- The host and container architectures were compatible.
- The affected local image contained a zero-byte entrypoint.
- OpenSSL shared libraries could not be loaded.
- Two previously deployed cached images remained usable.
- System journal messages indicated possible unclean shutdowns.
- No direct filesystem or disk I/O errors were found in the
  inspected kernel logs.

The observations were consistent with local image or snapshot
corruption. The precise underlying storage failure mechanism
was not established.

Recovery was performed through a Git commit restoring a
previously validated immutable Nginx image digest.

Argo CD automatically reconciled the deployment. Nginx
configuration validation and both HTTPS health endpoints
passed. All unrelated Pod identities and all five PVC
identities were preserved.

No cluster restart, volume deletion or manual synchronization
was required.

The recovered image predates the removal of an unused RPM
specification file. The current source-tree tracking value was
intentionally retained because that removal did not affect
the main Nginx Docker image contents. This is a documented
exception to the normal image promotion workflow.

The incident demonstrates application recovery using GitOps
but does not establish storage integrity or disaster recovery
guarantees.

## Security and Limitations

This repository is designed for educational and demonstration purposes.
It is not a production-ready platform.

- The Kubernetes cluster and stateful applications are single-node.
- Kafka and Elasticsearch do not provide replica-based redundancy.
- Local-path storage is tied to the node.
- Nginx uses a self-signed laboratory TLS certificate.
- The legacy X-XSS-Protection header is retained for compatibility
  with the original project requirements.
- FTP and internal Kafka/Elasticsearch connections are unencrypted.
- AKHQ and Kibana use HTTP in the reference environment.
- Example Compose credentials must not be reused in production.
- The custom images and source repository are public.
- Application Secrets are provisioned outside Git.
- The log generator does not guarantee delivery of every event.
- Rsyslog file rotation is not configured.
- Automatic pruning is intentionally disabled.
- Initialization Job updates require controlled handling.
- Full disaster recovery and data restoration are not validated.
- Zero data loss, high availability and production-scale performance
  are not guaranteed.

The source-based Nginx installation and containerized RPM workflow
were tested separately. Native RPM installation and a complete
fresh-cluster GitOps bootstrap were not independently validated.

The project demonstrates the practical integration of containerization,
Kubernetes, automated CI/CD and declarative GitOps workflows.

## Lab Credential Management

Human-facing Kubernetes services use the standardized
username `admin`.

| Service | Username | Password policy | Access |
|---|---|---|---|
| Grafana | admin | Shared | Administrator |
| Argo CD | admin | Shared | Administrator |
| Nginx | admin | Shared | Basic Auth |
| AKHQ | admin | Shared | Reader |
| Elasticsearch | admin | Shared | Superuser |
| Kibana | admin | Shared | Superuser |
| FTP | admin | Dedicated | Read-only |

Internal service credentials remain independent.

Application credentials are stored outside Git in:

    ~/projects/lab-config/k8s-credentials.json

The credential file must retain mode 600 and should
be backed up securely.

For fresh installations, the Secret bootstrap prompts
for the shared lab password and generates independent
internal credentials.

After Elasticsearch becomes available, open a
localhost-only port forward:

    kubectl -n devops port-forward svc/elasticsearch 19200:9200

Then run:

    python3 scripts/ensure-elk-admin.py

The recovery script creates the administrator if missing
and validates authentication without overwriting an
existing account.

Grafana and Argo CD administrator credentials must
be configured separately during fresh-cluster recovery.

Use SSH tunnels when accessing HTTP-based interfaces.

FTP uses a dedicated password because its transport
is not encrypted.

Shared human credentials are a lab-only convenience
and are not recommended for production environments.

The complete fresh-cluster credential recovery procedure
has not been independently tested.
