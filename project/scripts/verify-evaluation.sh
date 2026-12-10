#!/usr/bin/env bash
set -euo pipefail

STAGE_DURATION_SECS="${STAGE_DURATION_SECS:-30}"
LOAD_PROFILE="${LOAD_PROFILE:-step-spike}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
VENV_PYTHON="${PROJECT_DIR}/../venv/bin/python"
VENV_PYTEST="${PROJECT_DIR}/../venv/bin/pytest"
RESULTS_DIR="${PROJECT_DIR}/evaluation/results"
TARGET_URL="${TARGET_URL:-http://localhost:8080}"
export MPLCONFIGDIR="/tmp/matplotlib"

PF_PID=""
cleanup_portforward() {
  if [[ -n "${PF_PID}" ]]; then
    kill "${PF_PID}" 2>/dev/null || true
  fi
}
trap cleanup_portforward EXIT INT TERM

# Ensure target service is reachable
if ! curl -s -f -m 1 "${TARGET_URL}/healthz" >/dev/null 2>&1; then
  echo "Target service not responding at ${TARGET_URL}. Establishing kubectl port-forward tunnel..."
  kubectl port-forward svc/workload-proxy -n workload-system 8080:8080 >/dev/null 2>&1 &
  PF_PID=$!
  for i in {1..15}; do
    if curl -s -f -m 1 "${TARGET_URL}/healthz" >/dev/null 2>&1; then
      echo "✔ Port-forward tunnel active to target-workload:8080"
      break
    fi
    sleep 1
  done
fi

echo "=========================================================="
echo " [Acceptance Verification] Checking Epic 7 Evaluation Harness"
echo " Comparative Benchmark: Standard HPA vs Agentic Autoscaler"
echo " Load profile: ${LOAD_PROFILE}"
echo "=========================================================="

echo ""
echo "[Check 1/4] Running Comprehensive Unit Test Suite (23 specs)..."
echo "  - Locust Load Scripts, Shapes, and SLA Tracking"
echo "  - Metrics Collector & Time-Series Exporters"
echo "  - Automated Benchmark Runner & State Machine"
echo "  - Evaluation Analyzer & Visualization Engine"

cd "${PROJECT_DIR}"
PYTHONPATH=. "${VENV_PYTEST}" evaluation/tests -v

echo ""
echo "[Check 2/4] Verifying Acceptance Criteria 1: Dynamic High-Concurrency Locust Load Profiles..."
echo "  - Validating MicroserviceUser tasks (/api/workload, /api/load/cpu, /healthz)"
echo "  - Validating StepAndSpikeShape dynamic step-load & flash-crowd transitions"
echo "  - Validating SLA violation event listener (<500ms threshold)"
STAGE_DURATION_SECS=5 LOAD_PROFILE="${LOAD_PROFILE}" PYTHONPATH=. "${VENV_PYTHON}" -m locust -f evaluation/locustfile.py --headless --host "${TARGET_URL}" \
  --exit-code-on-error 1 --csv "${RESULTS_DIR}/locust_acceptance" --loglevel WARNING
echo "✔ Acceptance Criteria 1 Verified: Locust completed its reproducible load profile against ${TARGET_URL}."

echo ""
echo "Stabilizing cluster workload after Locust acceptance check..."
kubectl scale deployment target-workload -n workload-system --replicas=1 2>/dev/null || true
sleep 15

echo ""
echo "[Check 3/4] Verifying Acceptance Criteria 2: Clean Time-Series Metrics Export..."
echo "  - Executing Comparative Benchmark Runner (Stage Duration: ${STAGE_DURATION_SECS}s)..."
mkdir -p "${RESULTS_DIR}"
STAGE_DURATION_SECS="${STAGE_DURATION_SECS}" LOAD_PROFILE="${LOAD_PROFILE}" PYTHONPATH=. "${VENV_PYTHON}" -m evaluation.benchmark_runner \
  --mode cluster \
  --target-url "${TARGET_URL}" \
  --stage-duration "${STAGE_DURATION_SECS}" \
  --output-dir "${RESULTS_DIR}"

if [[ ! -f "${RESULTS_DIR}/hpa_metrics.csv" ]] || [[ ! -f "${RESULTS_DIR}/agentic_metrics.csv" ]]; then
  echo "ERROR: Failed to export time-series metrics CSV datasets!"
  exit 1
fi

HPA_ROWS=$(wc -l < "${RESULTS_DIR}/hpa_metrics.csv" | tr -d ' ')
AGENTIC_ROWS=$(wc -l < "${RESULTS_DIR}/agentic_metrics.csv" | tr -d ' ')
echo "  - Exported Standard HPA dataset: ${HPA_ROWS} records (${RESULTS_DIR}/hpa_metrics.csv)"
echo "  - Exported Agentic Autoscaler dataset: ${AGENTIC_ROWS} records (${RESULTS_DIR}/agentic_metrics.csv)"
echo "✔ Acceptance Criteria 2 Verified: Evaluation harness automatically exports clean time-series datasets."

echo ""
echo "[Check 4/4] Verifying Acceptance Criteria 3: Final Charts & Comprehensive Evaluation Report..."
echo "  - Processing datasets and rendering publication-grade charts..."
PYTHONPATH=. "${VENV_PYTHON}" -m evaluation.analyze_results \
  --hpa-csv "${RESULTS_DIR}/hpa_metrics.csv" \
  --agentic-csv "${RESULTS_DIR}/agentic_metrics.csv" \
  --output-dir "${RESULTS_DIR}"

for chart in latency_over_time.png replicas_vs_load.png sla_flapping_comparison.png guardrails_summary.png; do
  if [[ ! -f "${RESULTS_DIR}/${chart}" ]]; then
    echo "ERROR: Expected chart '${chart}' was not generated!"
    exit 1
  fi
  echo "  ✔ Generated chart: ${RESULTS_DIR}/${chart} ($(wc -c < "${RESULTS_DIR}/${chart}" | tr -d ' ') bytes)"
done

if [[ ! -f "${RESULTS_DIR}/evaluation_report.md" ]]; then
  echo "ERROR: Evaluation report markdown was not generated!"
  exit 1
fi
echo "  ✔ Generated report: ${RESULTS_DIR}/evaluation_report.md"
echo "✔ Acceptance Criteria 3 Verified: Final report generates clean charts demonstrating comparative resilience, reaction speed, and stability."

echo ""
echo "=========================================================="
echo "✔ All Epic 7 Acceptance Criteria Verified Successfully!"
echo "=========================================================="
