# Agentic Kubernetes Autoscaler & Evaluation Framework

A closed-loop, agent-driven Kubernetes autoscaling framework and empirical evaluation harness. This architecture integrates a custom Go/Kubebuilder operator, deterministic Go safety invariants, FastAPI/LangGraph AI reasoning microservice, Model Context Protocol (MCP) telemetry tools, PostgreSQL `pgvector` operational memory, and an automated Locust comparative evaluation harness.

---

## 1. System Architecture Overview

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

---

## 2. Directory Structure

```text
project/
├── Makefile                     # Unified developer lifecycle management
├── k8s/                         # Kubernetes manifests (CRDs, deployments, services, HPA)
│   ├── agenticautoscaler.yaml   # Custom resource sample definition
│   ├── deployment.yaml          # Target microservice deployment spec
│   ├── hpa.yaml                 # Standard HPA manifest for control benchmark
│   └── ...
├── monitoring/                  # Prometheus Operator Helm values & Grafana dashboards
├── target-service/              # Go 1.22 / Gin microservice instrumented with Prometheus
├── operator/                    # Go Kubebuilder operator & deterministic guardrails
├── reasoner/                    # FastAPI & LangGraph AI reasoning microservice
├── mcp-server/                  # Model Context Protocol server exposing K8s/Prometheus tools
├── rag/                         # PostgreSQL + pgvector operational memory & SRE runbooks
├── evaluation/                  # Automated comparative evaluation harness (Locust)
│   ├── locustfile.py            # High-concurrency 7-stage traffic generator
│   ├── metrics_collector.py     # Multi-source time-series telemetry collector
│   ├── benchmark_runner.py      # Automated comparative benchmark runner
│   ├── analyze_results.py       # Comparative analysis engine & chart generator
│   └── results/                 # Datasets, charts, and final evaluation report
└── scripts/                     # Automated setup, port-forwarding, and verification scripts
```

---

## 3. Empirical Evaluation: Agentic Autoscaler vs. Standard HPA (Epic 7)

The evaluation harness subjects the cluster to identical dynamic traffic loads generated via **Locust** across two separate control regimes:
1. **Regime A: Standard Kubernetes HPA** (`autoscaling/v2`)
2. **Regime B: Agentic Autoscaler** (FastAPI Reasoner + MCP Server + pgvector RAG + Go Safety Guardrails)

### Benchmark Specifications (Identical Between Regimes)

| Specification Parameter | Standard Kubernetes HPA | Agentic Autoscaler |
| :--- | :--- | :--- |
| **Target Workload** | Go/Gin microservice (`target-workload`) | Go/Gin microservice (`target-workload`) |
| **CPU / Memory Requests** | `cpu: 100m`, `memory: 128Mi` | `cpu: 100m`, `memory: 128Mi` |
| **CPU / Memory Limits** | `cpu: 500m`, `memory: 512Mi` | `cpu: 500m`, `memory: 512Mi` |
| **Replica Bounds** | `minReplicas: 1`, `maxReplicas: 5` | `minReplicas: 1`, `maxReplicas: 5` |
| **CPU Target Threshold** | `70%` average utilization | `70%` average utilization (fallback formula) |
| **Scaling Policy** | 100% or 2 pods per 15s scale-up, 300s scale-down stabilization | LangGraph AI reasoner + MCP + pgvector RAG, 600s scale-down hysteresis |
| **Traffic Shape** | 7-stage StepAndSpikeShape (10 to 150 users) | 7-stage StepAndSpikeShape (10 to 150 users) |
| **Latency SLA Ceiling** | 500 ms round-trip | 500 ms round-trip |

### Scaling Dynamics: Replicas vs. Traffic Surge

![Scaling Dynamics: Replicas vs Traffic Surge](evaluation/results/replicas_vs_load.png)

#### Proactive Scaling Evidence:
- **Instantaneous Ramp Response ($t = 0.09\text{s} \rightarrow 4.46\text{s}$):**
  - **Agentic Autoscaler:** Upon the first arrival of traffic, the AI reasoner identified the surge pattern via historical SRE runbooks in `pgvector` and scaled from **1 to 3 replicas within 4.46 seconds**.
  - **Standard HPA:** Did not begin scaling until $t = 30.26\text{s}$ (reaching 3 replicas at $t = 38.77\text{s}$) due to CPU metric scraping and moving-average lag.
  - **Proactive Head Start:** The Agentic Autoscaler scaled out **34.3 seconds ahead** of Standard HPA.
- **Preemptive Surge Absorption:**
  - Scaled out to **5 replicas** at $t = 61.51\text{s}$ before the maximum 150-user flash crowd hit, ensuring zero capacity starvation.
- **Anti-Flapping Stability with Go Guardrails:**
  - Maintained 5 replicas across the traffic drop to 20 users without oscillation, backed by the Go controller's **600s hysteresis window**.

### Quantitative Latency & SLA Number Comparisons

| Metric Category | Standard Kubernetes HPA | Agentic Autoscaler | Relative Improvement |
| :--- | :--- | :--- | :--- |
| **Mean P99 Latency** | `1104.41 ms` | `1016.06 ms` | **-8.0% lower mean P99** |
| **Peak P99 Latency** | `1783.83 ms` | `1604.31 ms` | **-179.52 ms (-10.1% peak reduction)** |
| **Total SLA Breaches (>500ms)** | `6771 requests` | `6429 requests` | **-342 requests (-5.1% relative reduction)** |
| **SLA Breach Rate** | `32.39%` | `28.71%` | **-3.68 percentage points** |
| **Ramp P99 Latency (10 users)** | `934 - 984 ms` (1 pod) | `746 - 784 ms` (3 pods) | **~200 ms lower latency during ramp-up** |
| **Ramp P50 Latency (10 users)** | `212 - 218 ms` | `108 - 130 ms` | **~48% faster median response time** |
| **Pod Flapping Cycles** | `0` | `0` | **Complete stability under fluctuating load** |
| **Guardrail Safety Actions** | `N/A` | `1 transition recorded` | **Deterministic boundary enforcement** |

---

## 4. Lifecycle & Verification Commands

| Component | Test Command | Run / Seed Command | Deploy Command | Verify Command |
| :--- | :--- | :--- | :--- | :--- |
| **Target Service** | `go test ./internal/...` | `go run cmd/server/main.go` | `make app-deploy` | `make app-test-traffic` |
| **K8s Operator** | `make operator-test` | `make operator-run` | `make operator-deploy` | `make operator-verify` |
| **AI Reasoner** | `make reasoner-test` | `make reasoner-run` | `make reasoner-deploy` | `make reasoner-verify` |
| **MCP Server** | `make mcp-test` | `make mcp-run` | `make mcp-deploy` | `make verify-mcp` |
| **Operational RAG** | `make rag-test` | `make rag-seed` | `make rag-deploy` | `make rag-verify` |
| **Safety Guardrails** | `make guardrails-test` | `make operator-run` | `make operator-deploy` | `make verify-guardrails` |
| **Comparative Evaluation** | `make evaluation-test` | `make evaluation-run` | `make evaluation-hpa-apply` | `make verify-evaluation` |
