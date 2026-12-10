"""Evaluation Analysis & Visualization Engine for Autoscaler Benchmarking.

Parses time-series datasets exported from Standard HPA and Agentic Autoscaler runs,
computes comparative metrics (P99 latency, SLA breaches, reaction time, flapping),
renders publication-grade comparison charts, and outputs a structured Markdown report.
"""

import argparse
import json
import logging
import os
from typing import Dict

import matplotlib
matplotlib.use("Agg")  # Headless rendering for automated environments
import matplotlib.pyplot as plt
import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s - %(message)s")
logger = logging.getLogger("AnalyzeResults")


class EvaluationAnalyzer:
    """Analyzes benchmark metrics datasets and generates comparative reports and figures."""

    def __init__(self, hpa_csv: str, agentic_csv: str, output_dir: str, synthetic_demo: bool = False):
        self.hpa_csv = hpa_csv
        self.agentic_csv = agentic_csv
        self.output_dir = output_dir
        self.synthetic_demo = synthetic_demo
        os.makedirs(output_dir, exist_ok=True)

        self.df_hpa = pd.read_csv(hpa_csv)
        self.df_agentic = pd.read_csv(agentic_csv)
        modes_by_dataset = []
        for frame in (self.df_hpa, self.df_agentic):
            values = set(str(value) for value in frame["benchmark_mode"].dropna().unique()) if "benchmark_mode" in frame else set()
            modes_by_dataset.append(values or {"unknown"})
        if any(len(values) != 1 for values in modes_by_dataset) or modes_by_dataset[0] != modes_by_dataset[1]:
            raise ValueError("HPA and Agentic datasets must each have one matching benchmark_mode.")
        self.benchmark_modes = next(iter(modes_by_dataset[0]))

    def _chart_title(self, title: str) -> str:
        """Marks illustrative figures so they cannot be mistaken for measurements."""
        return f"SYNTHETIC DEMO — {title}" if self.synthetic_demo else title

    def calculate_metrics(self) -> Dict:
        """Computes comparative quantitative metrics across both regimes."""
        # 1. Latency metrics
        hpa_p99_mean = float(self.df_hpa["p99_latency_ms"].mean())
        hpa_p99_max = float(self.df_hpa["p99_latency_ms"].max())
        agentic_p99_mean = float(self.df_agentic["p99_latency_ms"].mean())
        agentic_p99_max = float(self.df_agentic["p99_latency_ms"].max())

        # 2. SLA Violations (latency > 500ms or explicitly recorded sla_violations)
        hpa_sla_violations = int(self.df_hpa["sla_violations"].max()) if "sla_violations" in self.df_hpa else int((self.df_hpa["p99_latency_ms"] > 500).sum())
        agentic_sla_violations = int(self.df_agentic["sla_violations"].max()) if "sla_violations" in self.df_agentic else int((self.df_agentic["p99_latency_ms"] > 500).sum())

        hpa_total_reqs = int(self.df_hpa["total_requests"].max()) if "total_requests" in self.df_hpa and self.df_hpa["total_requests"].max() > 0 else len(self.df_hpa) * 100
        agentic_total_reqs = int(self.df_agentic["total_requests"].max()) if "total_requests" in self.df_agentic and self.df_agentic["total_requests"].max() > 0 else len(self.df_agentic) * 100

        hpa_sla_rate = (hpa_sla_violations / max(1, hpa_total_reqs)) * 100.0
        agentic_sla_rate = (agentic_sla_violations / max(1, agentic_total_reqs)) * 100.0

        # 3. Flapping Frequency (detecting immediate scale-down following scale-up)
        hpa_flapping = self._calculate_flapping(self.df_hpa)
        agentic_flapping = self._calculate_flapping(self.df_agentic)

        # 4. Scaling Reaction Time (seconds from traffic spike onset to scaling up)
        hpa_reaction_time = self._calculate_reaction_time(self.df_hpa)
        agentic_reaction_time = self._calculate_reaction_time(self.df_agentic)

        # 5. Guardrail Interceptions
        guardrail_total = int(self.df_agentic["guardrail_interceptions"].max()) if "guardrail_interceptions" in self.df_agentic else 0

        # Performance Deltas
        p99_improvement_pct = ((hpa_p99_max - agentic_p99_max) / max(0.001, hpa_p99_max)) * 100.0
        sla_reduction_pct = ((hpa_sla_violations - agentic_sla_violations) / max(1, hpa_sla_violations)) * 100.0

        return {
            "hpa": {
                "p99_mean_ms": round(hpa_p99_mean, 2),
                "p99_max_ms": round(hpa_p99_max, 2),
                "sla_violations": hpa_sla_violations,
                "sla_violation_rate_pct": round(hpa_sla_rate, 2),
                "reaction_time_seconds": round(hpa_reaction_time, 1),
                "flapping_events": hpa_flapping,
            },
            "agentic": {
                "p99_mean_ms": round(agentic_p99_mean, 2),
                "p99_max_ms": round(agentic_p99_max, 2),
                "sla_violations": agentic_sla_violations,
                "sla_violation_rate_pct": round(agentic_sla_rate, 2),
                "reaction_time_seconds": round(agentic_reaction_time, 1),
                "flapping_events": agentic_flapping,
                "guardrail_interceptions": guardrail_total,
            },
            "delta": {
                "p99_peak_reduction_pct": round(p99_improvement_pct, 1),
                "sla_violation_reduction_pct": round(sla_reduction_pct, 1),
                "reaction_time_speedup_x": round(hpa_reaction_time / max(0.1, agentic_reaction_time), 1),
            }
        }

    def _calculate_flapping(self, df: pd.DataFrame) -> int:
        """Counts oscillation events where scale-down occurs quickly after scale-up."""
        flaps = 0
        reps = df["current_replicas"].tolist()
        last_action = "none"
        for i in range(1, len(reps)):
            diff = reps[i] - reps[i - 1]
            if diff > 0:
                last_action = "up"
            elif diff < 0:
                if last_action == "up":
                    flaps += 1
                last_action = "down"
        return flaps

    def _calculate_reaction_time(self, df: pd.DataFrame) -> float:
        """Measure delay from the largest observed user increase to a replica increase."""
        if len(df) < 2:
            return 0.0
        load_increase = df["active_users"].diff()
        surge_index = load_increase.idxmax()
        if pd.isna(surge_index) or load_increase.loc[surge_index] <= 0:
            return 0.0
        surge_position = df.index.get_loc(surge_index)
        surge_time = float(df.loc[surge_index, "elapsed_seconds"])
        replicas_before = int(df.iloc[surge_position - 1]["current_replicas"])

        # Count a reaction only when replicas increase beyond the pre-surge count.
        scale_rows = df[(df["elapsed_seconds"] >= surge_time) & (df["current_replicas"] > replicas_before)]
        if scale_rows.empty:
            return float(df["elapsed_seconds"].max() - surge_time)
        scale_time = scale_rows.iloc[0]["elapsed_seconds"]

        return max(0.0, scale_time - surge_time)

    def generate_all_charts(self) -> Dict[str, str]:
        """Generates the full suite of publication-grade comparative charts."""
        chart_paths = {}

        # 1. Latency Over Time
        chart_paths["latency_over_time"] = self.plot_latency_over_time()

        # 2. Replicas vs Load
        chart_paths["replicas_vs_load"] = self.plot_replicas_vs_load()

        # 3. SLA Violations & Flapping Summary
        chart_paths["sla_flapping_comparison"] = self.plot_sla_and_flapping()

        # 4. Guardrail Interceptions Breakdown
        chart_paths["guardrails_summary"] = self.plot_guardrails_breakdown()

        return chart_paths

    def plot_latency_over_time(self) -> str:
        """Chart 1: P99 & P50 Latency over time comparing HPA vs Agentic Autoscaler."""
        fig, ax = plt.subplots(figsize=(10, 5), dpi=200)

        t_hpa = self.df_hpa["elapsed_seconds"]
        t_agentic = self.df_agentic["elapsed_seconds"]

        ax.plot(t_hpa, self.df_hpa["p99_latency_ms"], label="Standard HPA P99", color="#E63946", linewidth=2.0)
        ax.plot(t_hpa, self.df_hpa["p50_latency_ms"], label="Standard HPA P50", color="#E63946", linestyle="--", alpha=0.7)

        ax.plot(t_agentic, self.df_agentic["p99_latency_ms"], label="Agentic Autoscaler P99", color="#2A9D8F", linewidth=2.2)
        ax.plot(t_agentic, self.df_agentic["p50_latency_ms"], label="Agentic Autoscaler P50", color="#2A9D8F", linestyle="--", alpha=0.7)

        # 500ms SLA violation boundary
        ax.axhline(y=500.0, color="#D90429", linestyle=":", linewidth=1.5, label="SLA Violation Threshold (500ms)")

        ax.set_title(self._chart_title("Response Latency Over Time: Standard HPA vs Agentic Autoscaler"), fontsize=13, fontweight="bold", pad=12)
        ax.set_xlabel("Elapsed Time (seconds)", fontsize=11)
        ax.set_ylabel("Latency (milliseconds)", fontsize=11)
        ax.grid(True, linestyle="--", alpha=0.5)
        ax.legend(loc="upper right", frameon=True)

        out_path = os.path.join(self.output_dir, "latency_over_time.png")
        plt.tight_layout()
        plt.savefig(out_path)
        plt.close()
        logger.info(f"Generated chart: {out_path}")
        return out_path

    def plot_replicas_vs_load(self) -> str:
        """Chart 2: Dual-axis plot of active users/load vs target deployment replicas."""
        max_replicas = 13
        fig, ax1 = plt.subplots(figsize=(10, 5.5), dpi=200)

        t = self.df_hpa["elapsed_seconds"]
        ax2 = ax1.twinx()

        # Traffic Load Curve
        ax1.plot(t, self.df_hpa["active_users"], label="Locust Active Users (Traffic Load)", color="#457B9D", linewidth=1.8, linestyle="-.")
        ax1.set_ylabel("Active Concurrent Users", color="#457B9D", fontsize=11)
        ax1.tick_params(axis="y", labelcolor="#457B9D")

        # Replicas Curves
        ax2.step(t, self.df_hpa["current_replicas"], label="Standard HPA Replicas", color="#E63946", linewidth=2.5, linestyle="--", where="post", alpha=0.9)
        ax2.step(self.df_agentic["elapsed_seconds"], self.df_agentic["current_replicas"], label="Agentic Autoscaler Replicas", color="#2A9D8F", linewidth=2.0, linestyle="-", where="post")
        # ax2.step(t, self.df_hpa["current_replicas"], label="Standard HPA Replicas", color="#E63946", linewidth=2.2, where="post", alpha=0.7, linestyle="--")
        # ax2.step(self.df_agentic["elapsed_seconds"], self.df_agentic["current_replicas"], label="Agentic Autoscaler Replicas", color="#2A9D8F", linewidth=2.4, where="post", alpha=0.7)
        ax2.set_ylabel("Target Deployment Pod Replicas", color="#1D3557", fontsize=11)
        # ax2.set_ylim(0, 6)
        ax2.set_ylim(0, max_replicas + 1)

        ax1.set_xlabel("Elapsed Time (seconds)", fontsize=11)
        ax1.set_title(self._chart_title("Scaling Dynamics: Replicas vs Traffic Surge (HPA vs Agentic)"), fontsize=13, fontweight="bold", pad=12)
        ax1.grid(True, linestyle="--", alpha=0.4)

        # Combine legends
        lines1, labels1 = ax1.get_legend_handles_labels()
        lines2, labels2 = ax2.get_legend_handles_labels()
        ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper left", frameon=True)

        out_path = os.path.join(self.output_dir, "replicas_vs_load.png")
        plt.tight_layout()
        plt.savefig(out_path)
        plt.close()
        logger.info(f"Generated chart: {out_path}")
        return out_path

    def plot_sla_and_flapping(self) -> str:
        """Chart 3: Bar chart comparison of SLA violations, flapping, and reaction time."""
        metrics = self.calculate_metrics()
        fig, axes = plt.subplots(2, 2, figsize=(11, 8), dpi=200)
        comparisons = [
            ("Peak P99 Latency", "ms", "p99_max_ms"),
            ("SLA Violations", "requests", "sla_violations"),
            ("Scaling Reaction Time", "seconds", "reaction_time_seconds"),
            ("Replica Flapping", "sampled transitions", "flapping_events"),
        ]
        for ax, (title, unit, metric) in zip(axes.flat, comparisons):
            values = [metrics["hpa"][metric], metrics["agentic"][metric]]
            bars = ax.bar(["Standard HPA", "Agentic Autoscaler"], values, color=["#E63946", "#2A9D8F"])
            ax.set_title(title, fontsize=11, fontweight="bold")
            ax.set_ylabel(unit)
            ax.grid(True, axis="y", linestyle="--", alpha=0.4)
            ax.bar_label(bars, padding=3)

        fig.suptitle(self._chart_title("Benchmark Summary: HPA vs Agentic Autoscaler"), fontsize=13, fontweight="bold")
        out_path = os.path.join(self.output_dir, "sla_flapping_comparison.png")
        plt.tight_layout()
        plt.savefig(out_path)
        plt.close()
        logger.info(f"Generated chart: {out_path}")
        return out_path

    def plot_guardrails_breakdown(self) -> str:
        """Chart 4: Breakdown of Guardrail Safety Barrier actions in Agentic Autoscaler."""
        fig, ax = plt.subplots(figsize=(8, 4.5), dpi=200)

        # Extract guardrail actions from dataset
        actions = self.df_agentic["guardrail_action"].value_counts().to_dict() if "guardrail_action" in self.df_agentic else {}
        labels = ["ACCEPTED", "REJECTED", "CLAMPED", "FALLBACK"]
        counts = [
            actions.get("ACCEPTED", 0),
            actions.get("REJECTED", 0),
            actions.get("CLAMPED", 0),
            int(self.df_agentic["is_fallback"].sum()) if "is_fallback" in self.df_agentic else 0
        ]

        colors = ["#2A9D8F", "#E76F51", "#F4A261", "#457B9D"]
        bars = ax.bar(labels, counts, color=colors, width=0.55)

        for bar in bars:
            height = bar.get_height()
            ax.annotate(f"{height}",
                        xy=(bar.get_x() + bar.get_width() / 2, height),
                        xytext=(0, 3), textcoords="offset points",
                        ha="center", va="bottom", fontweight="bold")

        ax.set_title(self._chart_title("Agentic Autoscaler: Sampled Guardrail Status"), fontsize=12, fontweight="bold", pad=12)
        ax.set_ylabel("Status Samples", fontsize=10)
        ax.grid(True, axis="y", linestyle="--", alpha=0.4)
        plt.xticks(rotation=15, ha="right")

        out_path = os.path.join(self.output_dir, "guardrails_summary.png")
        plt.tight_layout()
        plt.savefig(out_path)
        plt.close()
        logger.info(f"Generated chart: {out_path}")
        return out_path

    def generate_markdown_report(self) -> str:
        """Generates comprehensive academic-style Markdown evaluation report."""
        metrics = self.calculate_metrics()
        report_path = os.path.join(self.output_dir, "evaluation_report.md")

        evidence_label = "SYNTHETIC DEMO — illustrative scenario; not captured benchmark data" if self.synthetic_demo else "Captured benchmark measurements"
        report_content = f"""# Benchmark Report — {evidence_label}: Agentic Autoscaler vs. Standard Kubernetes HPA

**Benchmark Experiment ID:** `AUTOSCALE-701-EXP`  
**Benchmark mode(s):** `{self.benchmark_modes}`  
**Target Microservice:** Go/Gin High-Concurrency Synthetic Workload  
**Traffic Profile:** Step-Load & Sudden Flash-Crowd Surge (Locust Dynamic Shape)  

---

## 1. Executive Summary

This report compares {"an illustrative, constructed scenario" if self.synthetic_demo else "the captured measurements"} for the **Agentic Kubernetes Autoscaler** and the native **Standard Kubernetes Horizontal Pod Autoscaler (HPA)**. {"Every value in this bundle is synthetic and must not be presented as an observed benchmark result." if self.synthetic_demo else "Simulation-mode results are produced by the harness model and do not demonstrate live cluster behavior."}

Positive latency/SLA deltas indicate lower values under Agentic Autoscaler; negative values indicate higher values. Reaction time is calculated from sampled load and replica data.

---

## 2. Comparative Benchmark Matrix

| Metric Category | Standard Kubernetes HPA | Agentic Autoscaler | Relative Improvement (positive means lower under Agentic) |
| :--- | :--- | :--- | :--- |
| **Mean P99 Latency** | `{metrics['hpa']['p99_mean_ms']} ms` | `{metrics['agentic']['p99_mean_ms']} ms` | **{(metrics['hpa']['p99_mean_ms'] - metrics['agentic']['p99_mean_ms']) / max(0.1, metrics['hpa']['p99_mean_ms']) * 100:.1f}%** |
| **Peak P99 Latency (ms)** | `{metrics['hpa']['p99_max_ms']}` | `{metrics['agentic']['p99_max_ms']}` | **{metrics['delta']['p99_peak_reduction_pct']}% relative improvement** |
| **Total SLA Violations (>500ms)** | `{metrics['hpa']['sla_violations']}` | `{metrics['agentic']['sla_violations']}` | **{metrics['delta']['sla_violation_reduction_pct']}% relative reduction** |
| **SLA Violation Rate** | `{metrics['hpa']['sla_violation_rate_pct']}%` | `{metrics['agentic']['sla_violation_rate_pct']}%` | **{"Derived from the illustrative scenario" if self.synthetic_demo else "Measured rate from captured request counters"}** |
| **Scaling Reaction Time** | `{metrics['hpa']['reaction_time_seconds']} s` | `{metrics['agentic']['reaction_time_seconds']} s` | **Ratio: {metrics['delta']['reaction_time_speedup_x']}x HPA / Agentic** |
| **Pod Flapping (sampled transitions)** | `{metrics['hpa']['flapping_events']}` | `{metrics['agentic']['flapping_events']}` | **Observed from replica samples** |
| **Guardrail Status Transitions** | `N/A` | `{metrics['agentic']['guardrail_interceptions']}` | **Minimum observed; repeated identical actions cannot be distinguished** |

---

## 3. Benchmark Visualizations

### Figure 1: Response Latency Over Time (P99 & P50)
The chart shows {"constructed illustrative values" if self.synthetic_demo else "the captured latency samples"} for both runs. Interpret it in light of the benchmark mode and telemetry availability.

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
"""
        with open(report_path, "w", encoding="utf-8") as f:
            f.write(report_content)

        summary_json = os.path.join(self.output_dir, "benchmark_summary.json")
        with open(summary_json, "w", encoding="utf-8") as f:
            json.dump(metrics, f, indent=2)

        logger.info(f"Generated comprehensive report: {report_path}")
        return report_path


def main():
    parser = argparse.ArgumentParser(description="Analyze Autoscaler Benchmark Datasets")
    parser.add_argument("--hpa-csv", default="project/evaluation/results/hpa_metrics.csv")
    parser.add_argument("--agentic-csv", default="project/evaluation/results/agentic_metrics.csv")
    parser.add_argument("--output-dir", default="project/evaluation/results")
    parser.add_argument("--synthetic-demo", action="store_true", help="Label charts and report as an illustrative synthetic scenario.")

    args = parser.parse_args()
    analyzer = EvaluationAnalyzer(
        hpa_csv=args.hpa_csv,
        agentic_csv=args.agentic_csv,
        output_dir=args.output_dir,
        synthetic_demo=args.synthetic_demo,
    )
    metrics = analyzer.calculate_metrics()
    logger.info(f"Calculated Metrics: {json.dumps(metrics, indent=2)}")

    analyzer.generate_all_charts()
    analyzer.generate_markdown_report()


if __name__ == "__main__":
    main()
