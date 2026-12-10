import math
from app.schemas.telemetry import ClusterMetricsPayload
from app.schemas.recommendation import ScalingRecommendationResponse, ScalingAction


def calculate_heuristic_scaling(
    payload: ClusterMetricsPayload,
    target_cpu: float = 65.0,
    latency_threshold_ms: float = 250.0,
    fallback_reason: str = "Deterministic SRE heuristic applied"
) -> ScalingRecommendationResponse:
    """
    Computes a deterministic rule-based scaling recommendation following
    standard Kubernetes HPA proportional math and latency safeguard thresholds.
    """
    current = max(1, payload.current_replicas)
    min_reps = payload.min_replicas
    max_reps = payload.max_replicas

    # 1. Base CPU proportional scaling: desired = ceil(current * (observed / target))
    if payload.cpu_utilization_percent is not None and payload.cpu_utilization_percent > 0:
        ratio = payload.cpu_utilization_percent / target_cpu
        desired_by_cpu = math.ceil(current * ratio)
    else:
        desired_by_cpu = current

    # Missing CPU is not evidence of spare capacity. Keep the current replica
    # count while traffic is active unless another observed signal (e.g. latency)
    # requires scaling up.
    traffic_active_without_cpu = (
        payload.cpu_utilization_percent is None and payload.http_requests_per_second > 0
    )
    if traffic_active_without_cpu:
        desired_by_cpu = current

    # 2. Latency / traffic surge check
    latency_driver = False
    if payload.http_p99_latency_ms > latency_threshold_ms:
        latency_driver = True
        # Under latency pressure, ensure at least one additional replica if not capped
        desired_by_cpu = max(desired_by_cpu, current + 1)

    # 3. Guard against aggressive downscaling if error rate is non-zero
    if payload.error_rate_percent > 2.0 and desired_by_cpu < current:
        desired_by_cpu = current

    # 4. Clamp within configured boundaries [min_replicas, max_replicas]
    clamped_target = max(min_reps, min(max_reps, desired_by_cpu))

    # 5. Determine action
    if clamped_target > current:
        action = ScalingAction.SCALE_UP
        if latency_driver:
            cpu_observation = (
                f"CPU at {payload.cpu_utilization_percent:.1f}%"
                if payload.cpu_utilization_percent is not None else "CPU telemetry unavailable"
            )
            driver = "P99_LATENCY"
            reason = (
                f"{fallback_reason}: P99 latency of {payload.http_p99_latency_ms:.1f}ms exceeds "
                f"threshold ({latency_threshold_ms}ms) with {cpu_observation}. "
                f"Scaling up from {current} to {clamped_target} replicas to relieve throughput bottleneck."
            )
        elif payload.cpu_utilization_percent is not None:
            driver = "CPU_UTILIZATION"
            reason = (
                f"{fallback_reason}: CPU utilization of {payload.cpu_utilization_percent:.1f}% exceeds target "
                f"({target_cpu}%). Proportional scale up calculated from {current} to {clamped_target} replicas."
            )
        else:
            driver = "REPLICA_BOUNDS"
            reason = (
                f"{fallback_reason}: CPU telemetry is unavailable. Scaling from {current} to {clamped_target} "
                "replicas to satisfy the configured replica bounds."
            )
    elif clamped_target < current:
        action = ScalingAction.SCALE_DOWN
        driver = "LOW_RESOURCE_DEMAND"
        cpu_observation = (
            f"CPU utilization ({payload.cpu_utilization_percent:.1f}%)"
            if payload.cpu_utilization_percent is not None else "CPU telemetry unavailable"
        )
        reason = (
            f"{fallback_reason}: {cpu_observation} and latency ({payload.http_p99_latency_ms:.1f}ms) "
            f"are comfortably below thresholds. "
            f"Safely consolidating workload from {current} to {clamped_target} replicas."
        )
    else:
        action = ScalingAction.MAINTAIN
        driver = "TRAFFIC_ACTIVE_CPU_UNAVAILABLE" if traffic_active_without_cpu else "STEADY_STATE"
        cpu_observation = (
            f"{payload.cpu_utilization_percent:.1f}%"
            if payload.cpu_utilization_percent is not None else "unavailable"
        )
        if traffic_active_without_cpu:
            reason = (
                f"{fallback_reason}: CPU telemetry is unavailable while traffic is active "
                f"({payload.http_requests_per_second:.1f} RPS). Do not infer spare CPU capacity; "
                f"maintaining {current} replicas absent a latency or error signal requiring scale-up."
            )
        else:
            reason = (
                f"{fallback_reason}: Telemetry (CPU: {cpu_observation}, "
                f"Latency: {payload.http_p99_latency_ms:.1f}ms) reflects balanced operating margin. "
                f"Maintaining current replica count of {current}."
            )

    return ScalingRecommendationResponse(
        workload_name=payload.workload_name,
        namespace=payload.namespace,
        current_replicas=payload.current_replicas,
        target_replicas=clamped_target,
        action=action,
        reasoning=reason,
        confidence_score=0.95,
        primary_metric_driver=driver,
        is_fallback=True,
        model_used="deterministic-heuristic"
    )
