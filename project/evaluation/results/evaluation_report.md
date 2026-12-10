# Benchmark Report — Captured benchmark measurements: Agentic Autoscaler vs. Standard Kubernetes HPA

**Benchmark Experiment ID:** `AUTOSCALE-701-EXP`  
**Benchmark mode(s):** `cluster`  
**Target Microservice:** Go/Gin High-Concurrency Synthetic Workload  
**Traffic Profile:** Step-Load & Sudden Flash-Crowd Surge (Locust Dynamic Shape)  

---

## 1. Executive Summary

This report compares the captured measurements for the **Agentic Kubernetes Autoscaler** and the native **Standard Kubernetes Horizontal Pod Autoscaler (HPA)**. Simulation-mode results are produced by the harness model and do not demonstrate live cluster behavior.

Positive latency/SLA deltas indicate lower values under Agentic Autoscaler; negative values indicate higher values. Reaction time is calculated from sampled load and replica data.

---

## 2. Comparative Benchmark Matrix

| Metric Category | Standard Kubernetes HPA | Agentic Autoscaler | Relative Improvement (positive means lower under Agentic) |
| :--- | :--- | :--- | :--- |
| **Mean P99 Latency** | `960.83 ms` | `943.97 ms` | **1.8%** |
| **Peak P99 Latency (ms)** | `1351.01` | `1592.41` | **-17.9% relative improvement** |
| **Total SLA Violations (>500ms)** | `6187` | `6481` | **-4.8% relative reduction** |
| **SLA Violation Rate** | `25.61%` | `27.42%` | **Measured rate from captured request counters** |
| **Scaling Reaction Time** | `116.8 s` | `119.4 s` | **Ratio: 1.0x HPA / Agentic** |
| **Pod Flapping (sampled transitions)** | `0` | `0` | **Observed from replica samples** |
| **Guardrail Status Transitions** | `N/A` | `2` | **Minimum observed; repeated identical actions cannot be distinguished** |

---

## 3. Benchmark Visualizations

### Figure 1: Response Latency Over Time (P99 & P50)
The chart shows the captured latency samples for both runs. Interpret it in light of the benchmark mode and telemetry availability.

![Latency Over Time](latency_over_time.png)

---

### Figure 2: Scaling Dynamics (Replicas vs Traffic Load)
Replica curves show the sampled scale-up and scale-down behavior in each run. Reaction time uses the largest upward change in active users as the surge point, then measures until replicas exceed the pre-surge count. HPA scale-down behavior is configured in `project/k8s/hpa.yaml`.

![Replicas vs Load](replicas_vs_load.png)

---

### Figure 3: SLA Violations & Stability Summary
Comparative bar charts contrasting total SLA breaches, peak latency, scaling latency, and flapping counts.

![SLA & Flapping Comparison](sla_flapping_comparison.png)

---

### Figure 4: Guardrail Safety Barrier Audit Breakdown
This chart counts sampled latest-status values. It is not a complete event audit because the controller status contains only its latest action.

![Guardrail Interceptions](guardrails_summary.png)

---

## 4. Key Engineering Insights

1. **Latency and SLA:** The values above are derived from the collected request and latency samples; collection gaps or missing telemetry can affect these results.
2. **Scaling behavior:** Replica counts and reaction times reflect the recorded samples and the active control regime reported by the runner.
3. **Guardrail observations:** The report shows status observed by the collector. The autoscaler status exposes its latest action, so repeated identical decisions between samples cannot be independently counted from that field alone.
