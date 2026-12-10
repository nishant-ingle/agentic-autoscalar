# CPU Telemetry Reliability Fix

## Acceptance criteria

- [x] Operator obtains CPU from Metrics API for target Deployment pods, requiring fresh metrics for every active pod with positive container CPU requests; aggregates usage/request as a weighted percentage.
- [x] Prometheus CPU fallback requires valid finite samples, fresh per-pod coverage, and matching request denominator; missing/error data stays unavailable.
- [x] Go payload distinguishes measured `0%` from unavailable (`null`) and records source, sample time, and coverage diagnostics.
- [x] Reasoner schema, fallback heuristic, graph prompts/analysis, and MCP handling support optional CPU. CPU unavailable does not drive CPU scaling; latency scales up and positive traffic prevents unsafe fallback downscale.
- [x] Tests cover weighted aggregation, missing/stale/zero-request/API-error cases, missing CPU quantity, valid measured-zero and invalid/partial/stale Prometheus fallback, serialization, and Reasoner decisions.
- [x] Independent review complete; final reviewer found no remaining correctness defects.
- [x] `make operator-test`, targeted Reasoner pytest suites, operator build, and Reasoner Docker build executed successfully. Full evaluation benchmark was not run.

## Work status

- Operator implementation: IMPLEMENTED (Metrics API integration, RBAC, per-pod validated fallback, explicit optional CPU and tests)
- Reasoner implementation: IMPLEMENTED and targeted tests passing
- Integration and independent review: VERIFIED (reviewer findings corrected and final read-only review clean)
- Verification: VERIFIED: `make operator-test` passed; targeted Reasoner pytest passed (17); `make operator-build` passed; `make reasoner-docker-build` passed. Full evaluation benchmark not run.
