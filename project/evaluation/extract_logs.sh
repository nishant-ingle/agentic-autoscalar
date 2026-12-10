#!/usr/bin/env bash

# read evaluation_report.md, hpa_metrics.csv, agentic_metrics.csv,
# latency_over_time.png, replicas_vs_load.png, and
# the captured logs from /Users/nishantingle/git/agentic_autoscalar/project/evaluation/results/logs/20261210_055246-logs
# to pinpoint what's holding the Agentic Autoscaler back.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SINCE="${SINCE:-15m}"
timestamp=$(date +"%Y%m%d_%H%M%S")
LOG_DIR="${SCRIPT_DIR}/results/logs/${timestamp}-logs"

mkdir -p "$LOG_DIR"
kubectl logs -n operator-system deployment/operator-controller-manager --since="$SINCE" > "$LOG_DIR/operator.log"
kubectl logs -n workload-system deployment/reasoner-service --since="$SINCE" > "$LOG_DIR/reasoner.log"
# kubectl logs -n workload-system deployment/mcp-server --since="$SINCE" > "$LOG_DIR/mcp.log"
kubectl logs -n workload-system -l app=target-workload --since="$SINCE" --prefix > "$LOG_DIR/target-workload.log"
kubectl get events -n workload-system --sort-by='.lastTimestamp' > "$LOG_DIR/events.txt"
kubectl describe agenticautoscaler target-workload-autoscaler -n workload-system > "$LOG_DIR/autoscaler_status.txt" 2>&1 || true
kubectl logs -n monitoring deployment/prometheus-server --since="$SINCE" --all-containers=true --prefix > "$LOG_DIR/prometheus.log" 2>&1 || true
kubectl logs -n monitoring deployment/grafana --since="$SINCE" > "$LOG_DIR/grafana.log" 2>&1 || true
kubectl get events -n monitoring --sort-by='.lastTimestamp' > "$LOG_DIR/monitoring-events.txt" 2>&1 || true

# Capture the CPU evidence behind collectTelemetry's PromQL calculation. The
# Prometheus TSDB keeps historical samples (default retention is days), so use
# the benchmark CSV timestamps to query the exact run window when available.
PROM_PORT="${PROM_PORT:-19090}"
kubectl port-forward -n monitoring svc/prometheus-server "${PROM_PORT}:80" >"$LOG_DIR/prometheus-port-forward.log" 2>&1 &
PROM_FORWARD_PID=$!
trap 'kill "$PROM_FORWARD_PID" 2>/dev/null || true' EXIT
for _ in $(seq 1 30); do
  if curl -fsS "http://127.0.0.1:${PROM_PORT}/-/ready" >/dev/null 2>&1; then break; fi
  sleep 1
done

if curl -fsS "http://127.0.0.1:${PROM_PORT}/-/ready" >/dev/null 2>&1; then
  PROM_URL="http://127.0.0.1:${PROM_PORT}" \
  RESULTS_DIR="${SCRIPT_DIR}/results" \
  OUT_DIR="$LOG_DIR" \
  python3 - <<'PY'
import csv, json, os, time, urllib.parse, urllib.request

base = os.environ["PROM_URL"]
out = os.environ["OUT_DIR"]
namespace, workload = "workload-system", "target-workload"
queries = {
    "cpu_rate_controller_selector": f'sum(rate(container_cpu_usage_seconds_total{{namespace="{namespace}",pod=~"{workload}-.*",container!="",container!="POD"}}[1m])) * 1000',
    "cpu_rate_by_pod": f'sum by (pod,container) (rate(container_cpu_usage_seconds_total{{namespace="{namespace}",pod=~"{workload}-.*"}}[1m]))',
    "cpu_raw_by_pod": f'container_cpu_usage_seconds_total{{namespace="{namespace}",pod=~"{workload}-.*"}}',
    "cpu_request_by_pod": f'kube_pod_container_resource_requests{{namespace="{namespace}",pod=~"{workload}-.*",resource="cpu",unit="core"}}',
    "cpu_container_inventory": f'count by (pod,container) (container_cpu_usage_seconds_total{{namespace="{namespace}",pod=~"{workload}-.*"}})',
}
def get(path, params):
    url = base + path + "?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=10) as r:
            return json.load(r)
    except Exception as e:
        return {"error": str(e), "url": url}
now = time.time()
with open(os.path.join(out, "prometheus-cpu-instant.json"), "w") as f:
    json.dump({"captured_at": now, "queries": {k: {"query": q, "response": get("/api/v1/query", {"query": q})} for k,q in queries.items()}}, f, indent=2)

# Query the saved benchmark window from the latest metrics CSVs, if retained.
times = []
for name in ("hpa_metrics.csv", "agentic_metrics.csv"):
    path = os.path.join(os.environ["RESULTS_DIR"], name)
    try:
        with open(path, newline="") as f:
            times.extend(float(row["timestamp"]) for row in csv.DictReader(f) if row.get("timestamp"))
    except (OSError, ValueError, KeyError):
        pass
if times:
    start, end = min(times)-60, max(times)+60
    step = "15s"
    with open(os.path.join(out, "prometheus-cpu-benchmark-range.json"), "w") as f:
        json.dump({"start": start, "end": end, "step": step,
                   "queries": {k: {"query": q, "response": get("/api/v1/query_range", {"query": q, "start": start, "end": end, "step": step})} for k,q in queries.items()}}, f, indent=2)
else:
    with open(os.path.join(out, "prometheus-cpu-benchmark-range.txt"), "w") as f:
        f.write("No benchmark CSV timestamps found; historical Prometheus query was not issued.\n")
PY
else
  echo "Prometheus port-forward did not become ready; see prometheus-port-forward.log" > "$LOG_DIR/prometheus-cpu-query-error.txt"
fi

kubectl top pods -n workload-system --containers > "$LOG_DIR/metrics-api-cpu-snapshot.txt" 2>&1 || true
kill "$PROM_FORWARD_PID" 2>/dev/null || true
trap - EXIT

echo "Logs saved to $LOG_DIR"
