# Kubernetes Migration — K3s Lab

## 1. Overview

This project extends the original Docker Compose implementation to a single-node Kubernetes environment using K3s. The migration preserves the core application functionality while introducing declarative workload management, service discovery, persistent storage, configuration management, and Kubernetes Secrets.

This is an educational, non-production lab. The original Docker Compose implementation and its volumes are retained separately; Kubernetes starts with a fresh synthetic dataset.

## 2. Lab Environment

| Component | Configuration |
|---|---|
| Hypervisor | VMware |
| Operating system | Ubuntu Server 24.04.5 LTS |
| Node | `k3s-server` |
| Node IP | `192.168.50.129` |
| CPU | 4 vCPU |
| RAM | 8 GB configured |
| Virtual disk | 80 GB (approximately 68 GiB root filesystem) |
| Kubernetes | K3s `v1.37.2+k3s1` |
| Container runtime | containerd |
| Networking | Flannel VXLAN |
| Pod CIDR | `10.42.0.0/16` |
| Service CIDR | `10.43.0.0/16` |
| StorageClass | `local-path` |
| Namespace | `devops` |
| Configuration management | Kustomize |
| External networking | K3s ServiceLB |

K3s was selected as a lightweight Kubernetes distribution for a resource-constrained local environment. Traefik is disabled; ServiceLB is retained to expose the required application ports without an additional ingress controller. Docker Compose workloads remain stopped. Docker is retained for building application images.

## 3. Application Architecture

```mermaid
flowchart TD
    G[Log Generator] -->|TCP 5140| R[Rsyslog]
    R -->|omfile| P[(Shared Logs PVC)]
    P -->|Read-only mount| F[FTP]
    R -->|omkafka| K[Kafka]
    K --> L[Logstash]
    A[AKHQ] -->|Read| K
    L -->|Write alias| E[Elasticsearch]
    B[Kibana] -->|Query| E
    K --- KP[(Kafka PVC)]
    E --- EP[(Elasticsearch PVC)]
    R --- RP[(Spool PVC)]
    N[Nginx] --- NP[(TLS PVC)]
    W[Windows Host] --> S[K3s ServiceLB]
    S --> F
    S --> A
    S --> B
    S --> N
```

## 4. Kubernetes Workloads

| Application | Resource | Replicas |
|---|---|---:|
| Kafka | StatefulSet | 1 |
| Elasticsearch | StatefulSet | 1 |
| Rsyslog | Deployment | 1 |
| Log Generator | Deployment | 1 |
| FTP | Deployment | 1 |
| Logstash | Deployment | 1 |
| Kibana | Deployment | 1 |
| Nginx | Deployment | 1 |
| AKHQ | Deployment | 1 |

Initialization Jobs:

- `kafka-init`: creates the Kafka topic and retention settings.
- `es-setup`: creates Elasticsearch users, roles, ILM policies, index templates, and the initial rollover index.
- `kibana-setup`: creates the data view, visualizations, and dashboards.

Kafka and Elasticsearch use StatefulSets for stable identities and dedicated persistent volume claims. The remaining applications use single-replica Deployments. Rsyslog and other single-instance Deployments use the Recreate strategy to avoid overlapping instances during ordinary updates.

Ops Portal and the optional Compose monitoring profile are outside the scope of this Kubernetes migration.

### Repository layout

```text
kustomization.yaml
k8s/
  namespace.yaml
  deployments/
  statefulsets/
  services/
  storage/
  jobs/
scripts/
  create-k8s-secrets.py
  kafka-init.sh
elk/
  setup/
  logstash/pipeline/
docs/
  KUBERNETES.md
```

## 5. Persistent Storage

| PersistentVolumeClaim | Requested capacity | Purpose |
|---|---:|---|
| `data-kafka-0` | 2 GiB | Kafka messages and KRaft metadata |
| `data-elasticsearch-0` | 10 GiB | Elasticsearch data |
| `rsyslog-logs` | 2 GiB | Shared log archive |
| `rsyslog-spool` | 1 GiB | Disk-assisted forwarding queue |
| `nginx-ssl` | 128 MiB | TLS certificate and private key |

All claims use the `local-path` StorageClass and ReadWriteOnce. Rsyslog and FTP share the logs PVC on the single node; FTP mounts it as read-only. ReadWriteOnce permits access from multiple pods on the same node, not arbitrary cross-node sharing.

Local-path storage does not provide cross-node replication or necessarily enforce requested capacity as a filesystem quota. The StatefulSets retain their claims when deleted or scaled down. The underlying PV reclaim policy is Delete.

**Data safety:** Do not delete the PVCs or namespace when data must be retained. Do not remove the original Compose volumes if the original dataset is still needed.

## 6. Networking

### External endpoints

| Application | Endpoint |
|---|---|
| Nginx Local | `https://192.168.50.129:8090/local/` |
| Nginx Redirect | `https://192.168.50.129:8008/net` |
| AKHQ | `http://192.168.50.129:8080` |
| Kibana | `http://192.168.50.129:5601` |
| FTP Control | `ftp://192.168.50.129:21` |
| FTP Passive | TCP 30000–30009 |

Four LoadBalancer Services expose these endpoints through the built-in K3s ServiceLB controller. Automatic LoadBalancer NodePort allocation is disabled. The FTP server advertises the node IP for passive transfers. Access was verified from the Windows host on the private VMware network.

### Internal endpoints

- Kafka: `kafka:9092`
- Elasticsearch: `elasticsearch:9200`
- Rsyslog: `rsyslog:5140`

Kafka and Elasticsearch also have headless Services for StatefulSet network identity. Kafka, Elasticsearch, and Rsyslog are not exposed through external LoadBalancer Services. ClusterIP alone is not a network isolation policy.

## 7. Configuration and Secrets

Kustomize generates three ConfigMaps:

- `pipeline-config`
- `kafka-init-config`
- `logstash-pipeline`

Kustomize rewrites references to generated ConfigMap names with content hashes. Reconcile workloads through the root Kustomization rather than directly applying individual manifests that reference generated ConfigMaps.

Application credentials are managed using five Kubernetes Secrets: `nginx-secret`, `ftp-secret`, `elk-secret`, `kibana-secret`, and `akhq-secret`. K3s secrets encryption at rest is enabled.

The local secret-management script is `scripts/create-k8s-secrets.py`. Generated credentials are retained outside Git in `~/projects/lab-config/k8s-credentials.json` with permissions `0600`. The script reuses existing credentials when available. The original AKHQ reader password hash is obtained from the local `.env` file during initial credential generation.

| Application | Username | Credential source |
|---|---|---|
| Nginx | `devops` | `nginx-secret`, `NGINX_PASSWORD` |
| FTP | `ftpuser` | `ftp-secret`, `FTP_PASSWORD` |
| Kibana UI | `elastic` | `elk-secret`, `ELASTIC_PASSWORD` |
| AKHQ | `devops-reader` | Locally configured reader password |
| Logstash | `logstash_internal` | `elk-secret`, `LOGSTASH_PASSWORD` |
| Kibana backend | `kibana_system` | `elk-secret`, `KIBANA_SYSTEM_PASSWORD` |

The AKHQ password is stored as a hash; the original password cannot be retrieved by decoding the Secret. Preserve the credential file and the matching database credentials across deployments. Do not regenerate credentials for existing persistent Elasticsearch data without a coordinated password rotation.

Never commit credential files, plaintext live passwords, private TLS keys, or the Kubernetes admin kubeconfig. Secret values are base64-encoded in the Kubernetes API, not protected from authorized readers by base64 itself. Avoid printing credentials in command traces, logs, screenshots, or shared output.

## 8. Container Images

The existing Docker images were imported into the K3s containerd image store in the `k8s.io` namespace. The manifests explicitly use `imagePullPolicy: IfNotPresent`.

| Image | Version/tag |
|---|---|
| `devops-net-nginx` | `latest` |
| `devops-net-rsyslog` | `latest` |
| `devops-net-log-generator` | `latest` |
| `devops-net-ftp` | `latest` |
| `devops-net-es-setup` | `latest` |
| `devops-net-kibana-setup` | `latest` |
| `apache/kafka` | `3.8.0` |
| `tchiotludo/akhq` | `0.25.1` |
| `elasticsearch` | `8.15.3` |
| `logstash` | `8.15.3` |
| `kibana` | `8.15.3` |

The Elastic Stack uses locally available Docker Hub image references. Digest equivalence with the original Elastic registry images has not been independently established. A corporate registry mirror is configured for Docker Hub access. Portable image distribution, immutable tags, and automated registry publishing are deferred to the CI/CD and GitOps phase.

## 9. Deployment and Operations

The validated deployment was performed incrementally:

1. Install and configure K3s.
2. Build or acquire the required container images.
3. Import the images into the K3s container runtime.
4. Create the namespace, ConfigMaps, and Secrets.
5. Deploy Kafka and Elasticsearch.
6. Run `kafka-init` and `es-setup`.
7. Deploy Rsyslog, Log Generator, and FTP.
8. Deploy Logstash and Kibana.
9. Run `kibana-setup`.
10. Deploy Nginx and AKHQ.
11. Configure external LoadBalancer Services.

For an already initialized environment, validate and reconcile the current manifests from the repository root:

```bash
kubectl kustomize . >/dev/null
kubectl apply --dry-run=server -k .
kubectl apply -k .
```

Inspect workload status:

```bash
kubectl -n devops get deployments,statefulsets,jobs
kubectl -n devops get pods,svc,pvc
kubectl -n devops top pods
```

A fresh installation requires the images and Secrets to be available before dependent workloads start. A single apply of the complete manifest set is not a validated fresh-cluster bootstrap procedure. Kustomize does not enforce application-level dependency ordering. Completed Jobs do not automatically rerun on an ordinary apply, and Job pod templates are generally immutable. Job lifecycle and dependency orchestration will be addressed during GitOps implementation.

Do not rerun initialization or delete persistent resources without reviewing the existing application state.

### Safe manual verification

Run from the node using its existing kubeconfig:

```bash
kubectl -n devops exec kafka-0 -c kafka -- \
  /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka:9092 \
  --describe --topic devops-logs

kubectl -n devops exec elasticsearch-0 -c elasticsearch -- sh -ec '
  curl -fsS --max-time 20 -u "elastic:$ELASTIC_PASSWORD" \
    http://127.0.0.1:9200/_cluster/health
'
```

From Windows PowerShell, download the FTP archive using the current FTP credential at the password prompt:

```powershell
curl.exe --fail --disable-epsv --no-ftp-skip-pasv-ip --user ftpuser ftp://192.168.50.129/myfirstlog.log --output "$env:USERPROFILE\Downloads\k8s-myfirstlog.log"
```

The Kibana dashboards are available at `/app/dashboards#/view/devops-dashboard-1` and `/app/dashboards#/view/devops-dashboard-2` on the Kibana endpoint.

## 10. Kafka and Elasticsearch Lifecycle Management

Kafka topic: `devops-logs`.

- Partitions: 3
- Replication factor: 1
- Retention: 10800000 ms (3 hours)
- Segment size: 64 MiB
- Segment duration: 1 hour

Elasticsearch index pattern: `devops-logs-*`; write alias: `devops-logs-write`; configured read alias: `devops-logs-read`; ILM policy: `devops-logs-rollover-policy`.

| Phase | Configuration |
|---|---|
| Hot | Rollover after 1 hour or 512 MB primary shard size |
| Warm | After 1 hour, read-only |
| Cold | After 3 hours |
| Delete | After 12 hours |

For rolled-over indices, subsequent phase ages are measured relative to rollover rather than original index creation. Automatic rollover from `devops-logs-000001` to `devops-logs-000002` was observed in the Kubernetes environment. The former index was no longer the write index, and the latter became the active write index.

Later lifecycle transitions and actual Kafka retention expiry were not validated in this environment.

## 11. Validation Results

Validation date: 2026-12-05.

| Check | Result |
|---|---|
| Application workloads | 9/9 Ready (7 Deployments, 2 StatefulSets) |
| Initialization Jobs | 3/3 Complete |
| Persistent volume claims | 5/5 Bound |
| LoadBalancer Services | 4/4 available |
| Nginx authentication | Anonymous/invalid credentials 401, valid credentials 200 |
| Nginx redirect and security headers | 302 to Google, expected headers present |
| External FTP download | Passed, approximately 420 KB |
| FTP anonymous login restriction | FTP 530, denied |
| FTP upload restriction | FTP 550, permission denied |
| AKHQ anonymous access | HTTP 401 |
| AKHQ authenticated topic access | HTTP 200 |
| AKHQ delete authorization | HTTP 403, missing TOPIC DELETE permission |
| Kibana dashboards | 2/2 working |
| Kibana visualizations | 5 available |
| Continuous log ingestion | Passed |
| Automatic ILM rollover | Passed |
| Node reboot recovery | Passed |
| Kafka and Elasticsearch persistence | Passed for observed records |
| Rsyslog file persistence | Passed for observed records |

At dashboard inspection, 1,190 documents were visible in the last hour; the observed ingestion rate was approximately 19–20 logs/minute, the average `iran.sun1_city_after` was 71.996, and Tehran represented 100% of the generated city values. Elasticsearch reported green health with 35 active shards and no unassigned shards.

A node reboot occurred at 06:52:54 UTC. Existing workloads recovered automatically. The cause of the reboot was not established. Kafka cluster and directory identities were preserved. The earliest Kafka message and Rsyslog file record (06:33:39 UTC) were retained. Elasticsearch retained 205 documents with pre-reboot timestamps. The five PV bindings remained unchanged.

These observations demonstrate persistence and recovery, not a guarantee of zero data loss. No deliberate independent pod recreation or full backup/restore test was performed. An earlier resource sample with all nine applications running showed approximately 3.1 GiB of aggregate application memory usage, 3.7 GiB of available node memory and 43 GiB of available root filesystem space.

## 12. Troubleshooting

### FTP segmentation fault

Repeated FTP container failures were observed with exit code 139. Kernel logs confirmed segmentation faults in vsftpd 3.0.5-0.2. The original TCP readiness probe was replaced with an exec probe that checks the IPv4 listening socket in `/proc/net/tcp` without opening a new FTP connection. The probe interval was also increased from 5 to 15 seconds.

The replacement pod remained healthy with zero restarts for more than one hour. FTP login, download, and access restrictions were subsequently validated. The modification is a validated operational workaround, not a conclusively identified source-level root cause. A readiness probe does not itself restart a container, and a listening-socket check is not a full FTP protocol health test.

### K3s CLI warning

The unprivileged K3s CLI reports permission warnings when reading the protected server configuration file. Kubernetes operations continue to work using the user's kubeconfig. Server configuration permissions are intentionally retained.

### Browser TLS warnings

Nginx uses a self-signed certificate with localhost-oriented SAN entries, not the node IP. Browser trust and hostname verification are not established. The lab tests verified HTTPS responses, not a trusted TLS chain. Kibana also displays a production configuration recommendation for `server.publicBaseUrl`; this did not prevent lab operation.

## 13. Security and Lab Limitations

- Single-node Kubernetes is not a high-availability architecture. Kafka and Elasticsearch use single replicas, and all persistent volumes depend on the same VM and physical host.
- FTP, AKHQ, Kibana, and internal Kafka traffic are not encrypted; Elasticsearch HTTP TLS is disabled. Credentials and services are intended for the private educational network only. ServiceLB does not establish a source-IP allowlist.
- Nginx uses a self-signed certificate without the node IP in its SAN. Browser certificate trust validation is not established.
- The legacy X-XSS-Protection header is retained for task compatibility; its presence does not establish modern XSS protection. The existing CSP permits inline content.
- ClusterIP Services do not constitute network isolation policies.
- The Rsyslog output file has no automatic rotation policy. Local-path PVC requests are not guaranteed disk quotas.
- Logstash uses its default memory queue. End-to-end exactly-once delivery is not guaranteed.
- Full backup/restore, independent pod recreation, and loss-free recovery have not been established.
- Kafka expiry and ILM warm/cold/delete transitions were not observed in the Kubernetes validation.
- Fresh-cluster bootstrap and registry-based deployment have not yet been validated.
- The Nginx static page still contains wording from the original Compose/RPM implementation. Updating this wording is deferred to the first automated build and deployment demonstration.

## 14. Next Phase

CI/CD and GitOps implementation will address automated manifest validation, application image builds, registry-based image distribution, immutable image versioning, runner integration, GitOps reconciliation, bootstrap Job ordering and lifecycle management, and deployment verification/rollback. The exact CI provider, registry, branch strategy, and Argo CD setup remain to be decided in Phase H.
