import pytest
from app.schemas.telemetry import ClusterMetricsPayload
from app.schemas.recommendation import ScalingAction
from app.services.graph import reasoning_graph, analyze_telemetry_node, _build_messages, rag_retriever
from app.services.heuristic import calculate_heuristic_scaling


@pytest.mark.asyncio
async def test_reasoning_graph_scale_up():
    payload = ClusterMetricsPayload(
        namespace="workload-system",
        workload_name="target-workload",
        current_replicas=2,
        min_replicas=1,
        max_replicas=9,
        cpu_utilization_percent=92.0,  # Far exceeds 65% target
        memory_utilization_percent=60.0,
        http_requests_per_second=350.0,
        http_p99_latency_ms=280.0,  # Exceeds 250ms threshold
        error_rate_percent=0.0
    )

    state = {
        "payload": payload,
        "target_cpu": 65.0,
        "latency_threshold_ms": 250.0,
        "analysis": {},
        "recommendation": None,
        "errors": []
    }

    result = await reasoning_graph.ainvoke(state)
    rec = result.get("recommendation")

    assert rec is not None
    assert rec.target_replicas > 2
    assert rec.target_replicas <= 5
    assert rec.action == ScalingAction.SCALE_UP
    assert len(rec.reasoning) > 10


@pytest.mark.asyncio
async def test_reasoning_graph_scale_down():
    payload = ClusterMetricsPayload(
        namespace="workload-system",
        workload_name="target-workload",
        current_replicas=4,
        min_replicas=1,
        max_replicas=9,
        cpu_utilization_percent=15.0,  # Very low CPU
        memory_utilization_percent=20.0,
        http_requests_per_second=10.0,
        http_p99_latency_ms=12.0,
        error_rate_percent=0.0
    )

    state = {
        "payload": payload,
        "target_cpu": 65.0,
        "latency_threshold_ms": 250.0,
        "analysis": {},
        "recommendation": None,
        "errors": []
    }

    result = await reasoning_graph.ainvoke(state)
    rec = result.get("recommendation")

    assert rec is not None
    assert rec.target_replicas < 4
    assert rec.target_replicas >= 1
    assert rec.action == ScalingAction.SCALE_DOWN


@pytest.mark.asyncio
async def test_reasoning_graph_maintain():
    payload = ClusterMetricsPayload(
        namespace="workload-system",
        workload_name="target-workload",
        current_replicas=2,
        min_replicas=1,
        max_replicas=9,
        cpu_utilization_percent=64.0,  # Right at the 65% target
        memory_utilization_percent=45.0,
        http_requests_per_second=120.0,
        http_p99_latency_ms=45.0,
        error_rate_percent=0.0
    )

    state = {
        "payload": payload,
        "target_cpu": 65.0,
        "latency_threshold_ms": 250.0,
        "analysis": {},
        "recommendation": None,
        "errors": []
    }

    result = await reasoning_graph.ainvoke(state)
    rec = result.get("recommendation")

    assert rec is not None
    assert rec.target_replicas == 2
    assert rec.action == ScalingAction.MAINTAIN


def test_unavailable_cpu_does_not_drive_heuristic_and_zero_remains_measured():
    common = dict(
        namespace="workload-system", workload_name="target-workload",
        current_replicas=3, min_replicas=1, max_replicas=9,
        memory_utilization_percent=0.0, http_requests_per_second=0.0,
        http_p99_latency_ms=20.0,
    )
    unavailable = ClusterMetricsPayload(**common, cpu_utilization_percent=None)
    unavailable_rec = calculate_heuristic_scaling(unavailable)
    assert unavailable_rec.target_replicas == 3
    assert unavailable_rec.primary_metric_driver == "STEADY_STATE"
    assert "unavailable" in unavailable_rec.reasoning

    # A measured zero is retained as a numeric observation, not rewritten to None.
    measured_zero = ClusterMetricsPayload(**common, cpu_utilization_percent=0.0)
    assert measured_zero.cpu_utilization_percent == 0.0
    zero_rec = calculate_heuristic_scaling(measured_zero)
    assert "CPU: 0.0%" in zero_rec.reasoning


def test_unavailable_cpu_with_active_traffic_does_not_infer_spare_capacity():
    payload = ClusterMetricsPayload(
        namespace="workload-system", workload_name="target-workload",
        current_replicas=3, min_replicas=1, max_replicas=9,
        cpu_utilization_percent=None, memory_utilization_percent=0.0,
        http_requests_per_second=25.0, http_p99_latency_ms=50.0,
    )
    rec = calculate_heuristic_scaling(payload)
    assert rec.target_replicas == 3
    assert rec.action == ScalingAction.MAINTAIN
    assert rec.primary_metric_driver == "TRAFFIC_ACTIVE_CPU_UNAVAILABLE"
    assert "25.0 RPS" in rec.reasoning
    assert "Do not infer spare CPU capacity" in rec.reasoning


def test_unavailable_cpu_still_scales_for_latency_and_is_labeled_in_prompt():
    payload = ClusterMetricsPayload(
        namespace="workload-system", workload_name="target-workload",
        current_replicas=2, min_replicas=1, max_replicas=9,
        cpu_utilization_percent=None, memory_utilization_percent=0.0,
        http_requests_per_second=10.0, http_p99_latency_ms=400.0,
    )
    rec = calculate_heuristic_scaling(payload)
    assert rec.target_replicas == 3
    assert rec.primary_metric_driver == "P99_LATENCY"
    assert "CPU telemetry unavailable" in rec.reasoning

    system, human = _build_messages({"payload": payload})
    assert "do not infer CPU is zero" in system
    assert "Observed CPU Utilization: unavailable" in human


def test_analysis_marks_cpu_availability_without_inventing_zero(monkeypatch):
    monkeypatch.setattr(rag_retriever, "retrieve_relevant_runbooks", lambda **kwargs: [])
    payload = ClusterMetricsPayload(
        namespace="workload-system", workload_name="target-workload",
        current_replicas=2, min_replicas=1, max_replicas=9,
        cpu_utilization_percent=None, memory_utilization_percent=0.0,
        http_requests_per_second=10.0, http_p99_latency_ms=50.0,
    )
    result = analyze_telemetry_node({"payload": payload, "analysis": {}})
    analysis = result["analysis"]
    assert analysis["cpu_ratio"] is None
    assert analysis["is_cpu_available"] is False
    assert analysis["is_cpu_high"] is False
    assert analysis["is_cpu_low"] is False

    payload.cpu_utilization_percent = 0.0
    measured = analyze_telemetry_node({"payload": payload, "analysis": {}})["analysis"]
    assert measured["cpu_ratio"] == 0.0
    assert measured["is_cpu_available"] is True
    assert measured["is_cpu_low"] is True
