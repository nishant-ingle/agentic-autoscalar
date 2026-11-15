"""Metrics Collector for comparative autoscaler evaluation.

Collects real-time telemetry across Prometheus, Kubernetes, and Locust during
benchmark runs, exporting structured time-series datasets (CSV/JSON) for downstream
analysis and visualization.
"""

import csv
import json
import logging
import os
import subprocess
import time
from dataclasses import dataclass, asdict
from typing import Dict, List, Optional
import requests

logger = logging.getLogger("MetricsCollector")


@dataclass
class MetricSample:
    timestamp: float
    elapsed_seconds: float
    regime: str  # "Standard-HPA" or "Agentic-Autoscaler"
    benchmark_mode: str
    active_users: int
    rps: float
    p50_latency_ms: float
    p90_latency_ms: float
    p95_latency_ms: float
    p99_latency_ms: float
    max_latency_ms: float
    total_requests: int
    sla_violations: int
    error_rate_pct: float
    desired_replicas: int
    current_replicas: int
    cpu_utilization_pct: float
    guardrail_interceptions: int
    guardrail_action: str
    is_fallback: bool


class MetricsCollector:
    """Collects and aggregates time-series metrics during autoscaler evaluation."""

    def __init__(
        self,
        regime: str,
        benchmark_mode: str = "unknown",
        prometheus_url: Optional[str] = None,
        locust_stats_url: Optional[str] = None,
        namespace: str = "workload-system",
        deployment_name: str = "target-workload",
        autoscaler_name: str = "target-workload-autoscaler",
        sla_threshold_ms: float = 500.0,
    ):
        self.regime = regime
        self.benchmark_mode = benchmark_mode
        self.prometheus_url = prometheus_url or os.getenv("PROMETHEUS_URL", "http://localhost:9090")
        self.locust_stats_url = locust_stats_url or os.getenv("LOCUST_STATS_URL", "http://localhost:8089")
        self.namespace = namespace
        self.deployment_name = deployment_name
        self.autoscaler_name = autoscaler_name
        self.sla_threshold_ms = sla_threshold_ms

        self.samples: List[MetricSample] = []
        self.start_time: float = 0.0
        self.is_running: bool = False
        self._cumulative_guardrail_interceptions: int = 0
        self._last_guardrail_action: str = "NONE"

    def start(self):
        """Initializes the collection timer."""
        self.start_time = time.time()
        self.is_running = True
        self.samples.clear()
        self._cumulative_guardrail_interceptions = 0
        self._last_guardrail_action = "NONE"
        logger.info(f"Started MetricsCollector for regime '{self.regime}'")

    def stop(self):
        """Halts collection."""
        self.is_running = False
        logger.info(f"Stopped MetricsCollector. Total samples: {len(self.samples)}")

    def collect_sample(
        self,
        active_users: int = 0,
        override_rps: Optional[float] = None,
        override_latencies: Optional[Dict[str, float]] = None,
        override_replicas: Optional[int] = None,
        override_cpu: Optional[float] = None,
        override_total_requests: Optional[int] = None,
        override_sla_violations: Optional[int] = None,
        override_error_rate_pct: Optional[float] = None,
        override_guardrail_action: Optional[str] = None,
    ) -> MetricSample:
        """Collects a single snapshot of system telemetry."""
        now = time.time()
        elapsed = now - (self.start_time if self.start_time > 0 else now)

        # 1. Gather Locust / Traffic Telemetry
        locust_metrics = self._query_locust_stats()
        rps = override_rps if override_rps is not None else locust_metrics.get("rps", 0.0)
        p50 = override_latencies.get("p50", 0.0) if override_latencies else locust_metrics.get("p50", 0.0)
        p90 = override_latencies.get("p90", 0.0) if override_latencies else locust_metrics.get("p90", 0.0)
        p95 = override_latencies.get("p95", 0.0) if override_latencies else locust_metrics.get("p95", 0.0)
        p99 = override_latencies.get("p99", 0.0) if override_latencies else locust_metrics.get("p99", 0.0)
        max_lat = override_latencies.get("max", 0.0) if override_latencies else locust_metrics.get("max", 0.0)
        total_reqs = override_total_requests if override_total_requests is not None else locust_metrics.get("total_requests", 0)
        sla_viols = override_sla_violations if override_sla_violations is not None else locust_metrics.get("sla_violations", 0)
        err_pct = override_error_rate_pct if override_error_rate_pct is not None else locust_metrics.get("error_rate_pct", 0.0)
        users = active_users or locust_metrics.get("active_users", 0)

        # 2. Gather Kubernetes Deployment Replicas
        k8s_replicas = self._query_k8s_replicas()
        current_reps = override_replicas if override_replicas is not None else k8s_replicas.get("current", 1)
        desired_reps = override_replicas if override_replicas is not None else k8s_replicas.get("desired", current_reps)

        # 3. Gather CPU Utilization
        cpu_pct = override_cpu if override_cpu is not None else self._query_cpu_utilization()

        # 4. Gather Guardrail Interceptions (for Agentic Autoscaler)
        guardrail_info = self._query_guardrail_status()
        action = override_guardrail_action if override_guardrail_action is not None else guardrail_info.get("action", "NONE")
        if action in ["CLAMPED", "REJECTED"] and (override_guardrail_action is not None or action != self._last_guardrail_action):
            self._cumulative_guardrail_interceptions += 1
        self._last_guardrail_action = action

        sample = MetricSample(
            timestamp=now,
            elapsed_seconds=round(elapsed, 2),
            regime=self.regime,
            benchmark_mode=self.benchmark_mode,
            active_users=users,
            rps=round(rps, 2),
            p50_latency_ms=round(p50, 2),
            p90_latency_ms=round(p90, 2),
            p95_latency_ms=round(p95, 2),
            p99_latency_ms=round(p99, 2),
            max_latency_ms=round(max_lat, 2),
            total_requests=total_reqs,
            sla_violations=sla_viols,
            error_rate_pct=round(err_pct, 2),
            desired_replicas=desired_reps,
            current_replicas=current_reps,
            cpu_utilization_pct=round(cpu_pct, 2),
            guardrail_interceptions=self._cumulative_guardrail_interceptions,
            guardrail_action=action,
            is_fallback=guardrail_info.get("is_fallback", False),
        )
        self.samples.append(sample)
        return sample

    def _query_locust_stats(self) -> Dict:
        """Polls Locust REST API if accessible."""
        stats = {
            "rps": 0.0,
            "p50": 0.0,
            "p90": 0.0,
            "p95": 0.0,
            "p99": 0.0,
            "max": 0.0,
            "total_requests": 0,
            "sla_violations": 0,
            "error_rate_pct": 0.0,
            "active_users": 0,
        }
        try:
            resp = requests.get(f"{self.locust_stats_url}/stats/requests", timeout=1.0)
            if resp.status_code == 200:
                data = resp.json()
                stats["rps"] = data.get("current_rps", 0.0)
                stats["active_users"] = data.get("user_count", 0)
                # Aggregate latency percentiles from total stats item
                for item in data.get("stats", []):
                    if item.get("name") == "Aggregated":
                        stats["total_requests"] = item.get("num_requests", 0)
                        num_failures = item.get("num_failures", 0)
                        if stats["total_requests"] > 0:
                            stats["error_rate_pct"] = (num_failures / stats["total_requests"]) * 100.0
                        stats["max"] = item.get("max_response_time", 0.0)
                # The current-window percentiles provide a time-series signal;
                # the aggregated stats percentiles cover the whole run to date.
                percentiles = data.get("current_response_time_percentiles", {})
                for percentile in (50, 90, 95, 99):
                    key = f"response_time_percentile_{percentile / 100:.2g}"
                    stats[f"p{percentile}"] = percentiles.get(key, 0.0) or 0.0
        except Exception:
            # Locust API may not be active; callers can provide overrides or simulated values
            pass
        return stats

    def _query_k8s_replicas(self) -> Dict[str, int]:
        """Queries deployment replicas from Kubernetes API via kubectl."""
        res = {"desired": 0, "current": 0}
        try:
            cmd = [
                "kubectl", "get", "deployment", self.deployment_name,
                "-n", self.namespace,
                "-o", "jsonpath={.spec.replicas},{.status.readyReplicas}"
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=2.0)
            if proc.returncode == 0 and proc.stdout:
                parts = proc.stdout.strip().split(",")
                desired = int(parts[0]) if parts[0].isdigit() else 1
                current = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
                res["desired"] = desired
                res["current"] = current
        except Exception:
            pass
        return res

    @staticmethod
    def _cpu_quantity_to_cores(value: str) -> float:
        """Converts a Kubernetes CPU quantity to cores."""
        if value.endswith("m"):
            return float(value[:-1]) / 1000.0
        if value.endswith("u"):
            return float(value[:-1]) / 1_000_000.0
        if value.endswith("n"):
            return float(value[:-1]) / 1_000_000_000.0
        return float(value)

    def _deployment_cpu_request_cores(self) -> float:
        """Returns the deployment's total requested CPU across desired replicas."""
        proc = subprocess.run(
            ["kubectl", "get", "deployment", self.deployment_name, "-n", self.namespace, "-o", "json"],
            capture_output=True, text=True, timeout=2.0, check=True,
        )
        deployment = json.loads(proc.stdout)
        containers = deployment["spec"]["template"]["spec"].get("containers", [])
        per_pod_request = sum(
            self._cpu_quantity_to_cores(container.get("resources", {}).get("requests", {}).get("cpu", "0"))
            for container in containers
        )
        replicas = int(deployment["spec"].get("replicas", 1) or 1)
        return per_pod_request * replicas

    def _query_cpu_utilization(self) -> float:
        """Queries CPU usage as a percentage of the deployment's CPU requests."""
        if self.prometheus_url:
            try:
                query = f'sum(rate(container_cpu_usage_seconds_total{{namespace="{self.namespace}",pod=~"{self.deployment_name}-.*",container!="",container!="POD"}}[1m]))'
                resp = requests.get(f"{self.prometheus_url}/api/v1/query", params={"query": query}, timeout=1.5)
                if resp.status_code == 200:
                    result = resp.json().get("data", {}).get("result", [])
                    if result and len(result) > 0:
                        usage_cores = float(result[0].get("value", [0, 0])[1])
                        requested_cores = self._deployment_cpu_request_cores()
                        if requested_cores > 0:
                            return max(0.0, usage_cores / requested_cores * 100.0)
            except Exception:
                pass

        # Fallback to kubectl top pod
        try:
            cmd = ["kubectl", "top", "pods", "-n", self.namespace, "-l", f"app={self.deployment_name}", "--no-headers"]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=2.0)
            if proc.returncode == 0 and proc.stdout:
                lines = proc.stdout.strip().split("\n")
                total_mcores = 0
                for line in lines:
                    cols = line.split()
                    if len(cols) >= 2 and cols[1].endswith("m"):
                        total_mcores += int(cols[1].rstrip("m"))
                requested_cores = self._deployment_cpu_request_cores()
                if requested_cores > 0:
                    return max(0.0, (total_mcores / 1000.0) / requested_cores * 100.0)
        except Exception:
            pass
        return 0.0

    def _query_guardrail_status(self) -> Dict:
        """Queries AgenticAutoscaler custom resource status for guardrail actions."""
        res = {"action": "NONE", "is_fallback": False}
        if self.regime != "Agentic-Autoscaler":
            return res

        try:
            cmd = [
                "kubectl", "get", "agenticautoscaler", self.autoscaler_name,
                "-n", self.namespace,
                "-o", "jsonpath={.status.lastGuardrailAction},{.status.fallbackEngaged}"
            ]
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=2.0)
            if proc.returncode == 0 and proc.stdout:
                parts = proc.stdout.strip().split(",")
                action = parts[0] if parts[0] else "NONE"
                fallback = parts[1].lower() == "true" if len(parts) > 1 else False
                res["action"] = action
                res["is_fallback"] = fallback
        except Exception:
            pass
        return res

    def export_to_csv(self, filepath: str):
        """Exports all recorded samples to a clean CSV dataset."""
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        if not self.samples:
            raise ValueError("No metric samples collected; refusing to export an empty benchmark dataset.")

        keys = list(asdict(self.samples[0]).keys())
        with open(filepath, mode="w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=keys)
            writer.writeheader()
            for s in self.samples:
                writer.writerow(asdict(s))
        logger.info(f"Successfully exported {len(self.samples)} rows to {filepath}")

    def export_to_json(self, filepath: str):
        """Exports all recorded samples to a structured JSON file."""
        os.makedirs(os.path.dirname(os.path.abspath(filepath)), exist_ok=True)
        data = [asdict(s) for s in self.samples]
        with open(filepath, mode="w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        logger.info(f"Successfully exported JSON dataset to {filepath}")
