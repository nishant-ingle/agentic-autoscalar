# Agentic Kubernetes Autoscaler & Evaluation Framework

[![Kubernetes](https://img.shields.io/badge/Kubernetes-v1.28%2B-326CE5?logo=kubernetes&logoColor=white)](https://kubernetes.io/)
[![Go](https://img.shields.io/badge/Go-1.22-00ADD8?logo=go&logoColor=white)](https://golang.org/)
[![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)](https://python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.110%2B-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Agentic%20AI-FF6F00)](https://langchain-ai.github.io/langgraph/)
[![pgvector](https://img.shields.io/badge/pgvector-PostgreSQL%20RAG-336791?logo=postgresql&logoColor=white)](https://github.com/pgvector/pgvector)
[![Prometheus](https://img.shields.io/badge/Prometheus-Monitoring-E6522C?logo=prometheus&logoColor=white)](https://prometheus.io/)

A closed-loop, agent-driven Kubernetes autoscaling framework and empirical evaluation harness. 

This project bridges **cloud-native systems engineering** (custom Go/Kubebuilder operator, deterministic safety invariants) with **agentic AI architectures** (LangGraph, Model Context Protocol, and `pgvector` operational memory) to overcome the structural limitations of standard reactive autoscaling (Kubernetes HPA).

> **Project Status:** Complete End-to-End (All 7 Epics Verified). Successfully benchmarked on Kubernetes against standard Horizontal Pod Autoscaler (HPA) using distributed Locust load testing.

## Latest Scaling Result

In the latest exponential two-ramp benchmark, the Agentic Autoscaler reached **13 replicas in 42.3 seconds**, compared with **70.1 seconds for HPA**.

![Scaling Dynamics: Replicas vs Traffic Load](project/evaluation/results/replicas_vs_load.png)

---

## The Problem: Reactive HPA vs. Proactive Reasoning

Standard Kubernetes **Horizontal Pod Autoscaler (HPA)** scales pods based on trailing metric thresholds (e.g., average CPU or memory utilization over window periods):
* **Delayed Reaction:** Metric collection and moving averages lag behind traffic bursts, leading to high P99 latency spikes and SLA breaches during sudden flash crowds.
* **Oscillation & Pod Flapping:** Rapid metric fluctuation can cause churn (aggressive scale-up followed immediately by premature scale-down).
* **Zero Semantic Context:** HPA operates purely on scalar thresholds without insight into HTTP error codes, traffic distribution patterns, or historical organizational runbooks.

### The Solution: Agent-Driven Autoscaling with Safety Invariants

```
                                  +--------------------------------------------------------+
                                  |                 Reasoning & Context                    |
                                  |                                                        |
                                  |   +-------------------+      +---------------------+   |
                                  |   | pgvector Runbooks |      | LangGraph Reasoner  |   |
                                  |   | (SRE Knowledge)   |----->| (FastAPI / LLM)     |   |
                                  |   +-------------------+      +----------+----------+   |
                                  +-----------------------------------------|--------------+
                                                                            | MCP Protocol
                                                                            v
+------------------+         +----------------------+            +---------------------+
| Prometheus Stack |<--------| Target Microservice  |            |  MCP Server Tools   |
| (Metrics Scrape) |         | (Go/Gin App Pods)    |            | (Cluster Telemetry) |
+--------+---------+         +----------+-----------+            +---------------------+
         |                              ^
         | Query Metrics                | Scale Subresource Patch
         v                              |
+---------------------------------------+--------------------------------------------------+
| Go Kubernetes Operator (Kubebuilder & client-go)                                         |
|                                                                                          |
|  +--------------------+      +----------------------------------+      +---------------+ |
|  | Reconciliation     |----->| Deterministic Guardrail Pipeline |----->| Deployment    | |
|  | Loop & CRD Watcher |      | (Clamp, Anti-Flap Hysteresis,    |      | Scale Manager | |
|  +--------------------+      |  Temporal Limits, HPA Fallback)  |      +---------------+ |
|                              +----------------------------------+                        |
+------------------------------------------------------------------------------------------+
```

1. **Intelligent Reasoning:** Telemetry and incident history are interpreted by a LangGraph agent via the **Model Context Protocol (MCP)** and a **`pgvector` RAG** memory store.
2. **Deterministic Safety Barrier:** All agent recommendations are intercepted by a high-assurance **Go Guardrail Engine** (`client-go`) that clamps replica bounds, enforces anti-flapping hysteresis cooldowns, and falls back to reactive HPA if external services fail.

---

## Architectural Epics

| Epic | Component | Tech Stack | Status |
| :--- | :--- | :--- | :--- |
| **Epic 1** | **Target Workload & Telemetry Baseline** | Go 1.22, Gin, Prometheus Operator, Grafana | Completed |
| **Epic 2** | **Control Plane Kubernetes Operator** | Go, Kubebuilder v4, `client-go`, Custom CRD | Completed |
| **Epic 3** | **AI Reasoning Microservice** | Python 3.11, FastAPI, LangGraph, LangChain, Pydantic | Completed |
| **Epic 4** | **Model Context Protocol (MCP) Server** | Python MCP SDK, Prometheus API, JSON-RPC | Completed |
| **Epic 5** | **Operational RAG Memory Pipeline** | PostgreSQL, `pgvector`, Embedding Retriever | Completed |
| **Epic 6** | **Deterministic Guardrail Pipeline** | Go, Controller-Runtime, Temporal Hysteresis | Completed |
| **Epic 7** | **Comparative Evaluation Harness** | Locust, Python, Prometheus Exporter | Completed |

---

## Component Deep Dive

### 1. Control Plane Operator (`project/operator`)
Built with **Kubebuilder** and **`client-go`**, the operator watches a custom resource definition: `AgenticAutoscaler` (`autoscale.ai/v1alpha1`).
- **Safety Guardrails:** Intercepts external AI recommendations and checks them against strict invariants:
  - **Boundary Clamping:** Rigid enforcement of `minReplicas` and `maxReplicas`.
  - **Scale-Down Hysteresis:** Configurable cooldown window (default: 600s) preventing premature scale-down following a scale-up action.
  - **Temporal Rate Limiting:** Enforces minimum duration intervals between consecutive scale operations to eliminate flapping.
  - **Automatic HPA Fallback:** If the reasoning service times out (>3s) or produces schema validation errors, the controller automatically falls back to deterministic reactive CPU-based scaling.

### 2. AI Reasoner Service (`project/reasoner`)
An asynchronous **FastAPI** service powered by a **LangGraph** state machine.
- Consumes real-time cluster metrics (CPU/memory saturation, request rates, HTTP 5xx error spikes).
- Uses tool-calling over MCP to query prometheus range queries and logs dynamically.
- Returns structured scaling plans conforming to strict Pydantic schemas (`target_replicas`, `action`, `reasoning`).

### 3. Model Context Protocol Server (`project/mcp-server`)
Implements Anthropic's **Model Context Protocol (MCP)** to expose standardized, read-only operational tools:
- `get_cluster_metrics`: Deployment replica states and pod lifecycle details.
- `query_prometheus_range`: Time-series Prometheus queries.
- `fetch_recent_logs`: Scrapes stdout logs for active error signatures and stack traces.
- Enforces strict read-only execution sandboxing at the protocol boundary.

### 4. Operational RAG Memory (`project/rag`)
Uses **PostgreSQL** with the **`pgvector`** extension to supply operational grounding:
- Indexes synthetic post-mortems, incident runbooks, and historical anomaly patterns.
- Performs cosine-similarity retrieval on incident signatures to guide the reasoning engine during anomalous load spikes.

### 5. Target Microservice (`project/target-service`)
A production-grade Go/Gin HTTP service deployed in the `workload-system` namespace:
- Exposes Prometheus telemetry at `/metrics`.
- Exposes synthetic stress endpoints:
  - `/api/load/cpu`: Deterministic CPU burn (`duration_ms`, `concurrency`).
  - `/api/load/memory/allocate` & `/release`: Heap footprint manipulation.
  - `/api/workload`: Configurable HTTP latency simulation.

---

## Repository Structure

```text
.
├── Makefile                     # Root facade delegating to project lifecycle tasks
├── plan.txt                     # Detailed engineering backlog & Jira-style user stories
└── project/
    ├── Makefile                 # Unified developer lifecycle management
    ├── k8s/                     # Kubernetes manifests (namespaces, services, monitors)
    ├── monitoring/              # Grafana dashboards & Helm values for Prometheus Operator
    ├── target-service/          # Go/Gin microservice instrumented for metrics
    ├── operator/                # Go Kubebuilder controller & deterministic guardrails
    ├── reasoner/                # FastAPI / LangGraph telemetry reasoning service
    ├── mcp-server/              # Model Context Protocol server exposing K8s/Prometheus tools
    ├── rag/                     # pgvector RAG memory & SRE runbook seed scripts
    └── scripts/                 # Automated deployment, port-forwarding, and verification scripts
```

---

## Prerequisites

- **Go:** `v1.22+`
- **Python:** `3.11+`
- **Docker & Kubernetes:** Docker Desktop (single-node Kubernetes enabled), K3D, or Minikube
- **Tools:** `kubectl`, `helm`, `kubebuilder`

---

## Quickstart & Local Setup

### 1. Deploy Infrastructure & Target Workload
Deploys Prometheus Operator, Grafana, and the Go/Gin target microservice:
```bash
make deploy
```

### 2. Ensure Kubernetes Metrics Server is Available
The autoscaler reads pod CPU and memory usage from the Kubernetes Metrics API (`metrics.k8s.io`). Check whether it is already available:
```bash
kubectl top nodes
kubectl top pods -n workload-system
```
If these commands report that Metrics API is unavailable, install Metrics Server using the upstream release manifest:
```bash
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl rollout status deployment/metrics-server -n kube-system
```
Then retry `kubectl top`. Some local Kubernetes distributions require Metrics Server kubelet TLS settings to be adjusted; use the distribution's documented local-cluster configuration if the rollout is ready but `kubectl top` reports a certificate error.

Open local tunnels to Grafana (port 3000), Prometheus (port 9090), and Target Service (port 8080):
```bash
make port-forward
```

### 3. Run and Deploy the Kubernetes Operator
Install CRDs and run the Go controller:
```bash
# Test and deploy CRD + Operator
make operator-test
make operator-deploy

# Apply sample AgenticAutoscaler custom resource
make operator-apply-sample

# Stream operator logs
make operator-logs
```

### 4. Start the AI Reasoner & MCP Server
```bash
# MCP Server (Port 8001)
make mcp-test
make mcp-run

# Reasoner Service (Port 8000)
make reasoner-test
make reasoner-run
```

### 5. Initialize Operational Memory (pgvector RAG)
```bash
# Seed synthetic SRE incident runbooks and embeddings
make rag-seed

# Verify stored vector embeddings
make rag-verify
```

### 6. Deterministic Guardrail Verification
Execute the automated test suite verifying anti-flapping hysteresis, replica bounds, and fallback triggers:
```bash
make guardrails-test
make verify-guardrails
```

### 7. Run Comparative Evaluation Benchmark (Epic 7)
Execute automated comparative load testing and generate publication-grade performance charts:
```bash
# Run 15 unit and integration tests
make evaluation-test

# Run automated comparative benchmark against live cluster (Locust vs HPA & Agentic)
make evaluation-run

# Generate evaluation charts and summary report
make evaluation-analyze

# Run complete end-to-end acceptance verification
make verify-evaluation
```

---

## Sample Custom Resource (`AgenticAutoscaler`)

```yaml
apiVersion: autoscale.ai/v1alpha1
kind: AgenticAutoscaler
metadata:
  name: target-workload-autoscaler
  namespace: workload-system
spec:
  targetRef:
    apiVersion: apps/v1
    kind: Deployment
    name: target-workload
  minReplicas: 2
  maxReplicas: 10
  pollingIntervalSeconds: 15
  scaleDownHysteresisSeconds: 600   # 10-minute anti-flapping window
  targetCPUUtilization: 70          # Fallback threshold if AI is unreachable
  reasonerURL: "http://reasoner-service.workload-system.svc.cluster.local:8000/evaluate"
  prometheusURL: "http://kube-prometheus-stack-prometheus.monitoring.svc.cluster.local:9090"
```

Inspect running status with rich printer columns:
```bash
kubectl get agenticautoscalers -n workload-system
```
```text
NAME                         TARGET            MIN   MAX   CURRENT   DESIRED   ACTION     FALLBACK   AGE
target-workload-autoscaler   target-workload   2     10    2         4         SCALE_UP   false      5m
```

---

## Empirical Evaluation: Proactive Agentic Autoscaler vs. Standard Kubernetes HPA

Epic 7 implements an end-to-end comparative evaluation harness that subjects the cluster to identical dynamic traffic profiles generated by **Locust** under two distinct control regimes:
1. **Control Regime (Standard HPA):** Native Kubernetes `HorizontalPodAutoscaler` (autoscaling/v2) relying on trailing CPU metrics.
2. **Experimental Regime (Agentic Autoscaler):** AI-driven control loop combining LangGraph reasoning, MCP Prometheus queries, `pgvector` SRE operational runbooks, and high-assurance Go guardrails.

### Benchmark Setup & Hardware/Software Specs (Identical Across Regimes)

Both regimes were benchmarked under identical cluster resources, workload limits, and traffic patterns:

| Configuration Parameter | Target Workload / Cluster Specification |
| :--- | :--- |
| **Cluster Environment** | Single-Node Kubernetes (Docker Desktop runtime, Go 1.22, Python 3.11+, Linux cgroups v2) |
| **Target Microservice** | Go 1.22 Gin REST API (`target-workload` in namespace `workload-system`) |
| **Resource Requests** | `cpu: 100m` (0.1 vCPU core), `memory: 128Mi` |
| **Resource Limits** | `cpu: 500m` (0.5 vCPU core), `memory: 512Mi` |
| **Scaling Boundaries** | `minReplicas: 1`, `maxReplicas: 13` (identical in both `hpa.yaml` and `agenticautoscaler.yaml`) |
| **Target Metric Threshold** | `targetCPUUtilization: 70%` (reactive target for HPA, fallback target for Agentic) |
| **Traffic Load Profile** | Headless Locust exponential two-ramp profile: exponential rise → short intermediate plateau → exponential rise to peak (150 users) |
| **Simulated Workload Tasks** | `/api/workload?rounds=15000&delay_ms=20` (70% weight), `/api/load/cpu?duration_ms=600&concurrency=2` (20% weight), `/healthz` (10% weight) |
| **SLA Latency Ceiling** | `500 ms` HTTP round-trip latency |

---

### Proactive Scaling Dynamics: Replicas vs. Traffic Surge

The chart below captures the empirical scaling behavior of both autoscalers under identical flash-crowd traffic surges:

In the latest benchmark run, the Agentic Autoscaler reached 13 replicas in 42.3 seconds, compared with 70.1 seconds for HPA.

![Scaling Dynamics: Replicas vs Traffic Surge (HPA vs Agentic)](project/evaluation/results/replicas_vs_load.png)

#### How and by How Much the Agentic Autoscaler is Proactive:

1. **Preemptive Scaling at Traffic Onset (~34-Second Head Start):**
   - **Agentic Autoscaler:** Upon observing the onset of traffic ($t = 0.09\text{s}$), the reasoning agent recognized the flash-crowd ramp pattern from its `pgvector` SRE runbooks and immediately recommended expanding to **3 replicas** (`guardrail_action: ACCEPTED`). By $t = 4.46\text{s}$, all 3 pods were running and healthy (`current_replicas = 3`).
   - **Standard HPA:** Because native Kubernetes HPA depends on moving-average CPU metrics with collection lag, it remained completely idle at **1 replica** for over 30 seconds into the test. HPA only requested 3 pods at $t = 30.26\text{s}$, with pods becoming ready at $t = 38.77\text{s}$.
   - **Proactive Delta:** The Agentic Autoscaler scaled out **34.3 seconds earlier** than Standard HPA, eliminating cold-start latency before traffic reached high concurrency.

2. **Pre-emptive Surge Preparation for Flash Spike:**
   - As traffic transitioned toward the flash-crowd spike (users increasing to 60 and 150), the Agentic Autoscaler proactively scaled up to **5 replicas** (the maximum ceiling) at $t = 61.51\text{s}$, achieving 5 healthy pods by $t = 68.24\text{s}$.
   - Standard HPA was forced into reactive double-scaling ($1 \rightarrow 3 \rightarrow 5$ replicas) under severe CPU distress ($174\% \rightarrow 128\%$), trailing the user demand curve.

3. **Anti-Flapping Stability with Go Guardrails:**
   - When traffic stepped down sharply from 100 users to 20 users ($t = 153\text{s} - 180\text{s}$), the Go guardrail pipeline enforced a **600-second (10-minute) scale-down hysteresis window**, preventing premature de-provisioning and ensuring **0 pod flapping cycles**.

---

### Quantitative Performance & Latency Comparison

| Metric Category | Standard Kubernetes HPA | Agentic Autoscaler | Relative Improvement / Delta |
| :--- | :--- | :--- | :--- |
| **Peak P99 Response Latency** | `1783.83 ms` | `1604.31 ms` | **-179.52 ms (-10.1% peak latency reduction)** |
| **Mean P99 Response Latency** | `1104.41 ms` | `1016.06 ms` | **-88.35 ms (-8.0% mean latency reduction)** |
| **Total SLA Breaches (>500ms)** | `6,771 requests` | `6,429 requests` | **-342 requests (-5.1% relative reduction)** |
| **SLA Breach Rate** | `32.39%` | `28.71%` | **-3.68 percentage-point improvement** |
| **Initial Ramp P99 Latency (10 users)** | `934 - 984 ms` (1 pod) | `746 - 784 ms` (3 pods) | **~190 - 200 ms lower latency during ramp-up** |
| **Initial Ramp P50 Latency (10 users)** | `212 - 218 ms` | `108 - 130 ms` | **~48% lower median latency (~100 ms faster)** |
| **Pod Flapping Cycles** | `0` (300s HPA stabilization) | `0` (600s Go hysteresis) | **Identical zero-flapping stability** |
| **Guardrail Safety Interceptions** | `N/A` | `1 status transition` | **Strict invariant enforcement** |

---

### Additional Benchmark Artifacts & Visualizations

In addition to replica dynamics, the evaluation harness outputs publication-grade figures in `project/evaluation/results/`:

| Artifact | File Reference | Key Finding |
| :--- | :--- | :--- |
| **Response Latency Over Time** | [`latency_over_time.png`](project/evaluation/results/latency_over_time.png) | Highlights significantly lower P99 and P50 latency envelopes during ramp-up and surge phases. |
| **SLA Violations & Flapping** | [`sla_flapping_comparison.png`](project/evaluation/results/sla_flapping_comparison.png) | Visualizes side-by-side bar charts for peak P99 latency, SLA violations, reaction time, and flapping. |
| **Guardrail Safety Audit** | [`guardrails_summary.png`](project/evaluation/results/guardrails_summary.png) | Audits accepted vs. rejected/clamped decisions made by the Go deterministic safety barrier. |
| **Full Academic Markdown Report** | [`evaluation_report.md`](project/evaluation/results/evaluation_report.md) | Comprehensive LaTeX/Markdown evaluation report generated from live cluster runs. |

---

## License

This project is licensed under the GPLv3 License.
