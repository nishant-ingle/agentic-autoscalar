# Repository Guidelines

## Project Structure

Application code is under `project/`: the Go/Kubebuilder operator (`operator/`), FastAPI/LangGraph Reasoner (`reasoner/`), MCP server (`mcp-server/`), RAG service (`rag/`), and Go target workload (`target-service/`). Kubernetes manifests and monitoring assets are in `project/k8s/` and `project/monitoring/`. Evaluation scripts, tests, reports, and plots are in `project/evaluation/`. The root `Makefile` forwards targets to `project/Makefile`.

## Development and Test Commands

Run project targets from the repository root or `project/`:

- `make operator-test`: generate, format, vet, and test the Go operator with envtest.
- `make app-test`: run target workload Go tests.
- `make reasoner-test`, `make mcp-test`, `make rag-test`: run the services’ pytest suites.
- `make evaluation-test`: test the evaluation harness without a cluster benchmark.
- `make operator-build`, `make reasoner-run`: build the operator or run the Reasoner locally.
- `make verify-evaluation`: run the full Locust/Kubernetes comparison; requires a configured cluster and takes several minutes.

Python dependencies and pytest configuration are maintained per service in `requirements.txt` and `pytest.ini`. Prefer Make targets to use the repository’s expected paths and environments.

## Style and Tests

Format Go with `gofmt`; use `PascalCase` for exported identifiers and `camelCase` for locals. The operator Makefile runs `go vet`; `project/operator/.golangci.yml` configures optional linting. Python uses four-space indentation, `snake_case` functions/modules, and `PascalCase` classes. Keep Kubernetes names and labels consistent across manifests, selectors, and tests.

Place Go tests beside packages as `*_test.go`. Python tests live in each service’s `tests/` directory and follow `test_<feature>.py`. Add or update tests with behavior changes. Use focused component targets while iterating; reserve full cluster/load verification for changes that need it.

## Commits and Pull Requests

Use short, imperative commit subjects, consistent with recent history (for example, “Add tests”). Keep commits focused. Pull requests should explain behavior changes, identify affected components, list verification commands and results, and link related issues when applicable. Include screenshots or charts for visual changes and note required cluster setup.

## Security and Configuration

Never commit credentials, populated `.env` files, kubeconfig data, or generated secrets. Keep local credentials in ignored files. Review RBAC and namespace scope when changing controller access.

### Engineering Execution

For engineering tasks, inspect the architecture, relevant files, Git status, and existing changes before editing. Identify affected components, interfaces, schemas, dependencies, and tests.

### Task Management
- Create an explicit checklist of acceptance criteria for substantial tasks.
- Track each requirement as NOT STARTED, IN PROGRESS, IMPLEMENTED, VERIFIED, or BLOCKED.
- Maintain `IMPLEMENTATION_PLAN.md` for substantial multi-component tasks.
- Update task status after meaningful milestones.
- Never mark an item VERIFIED without actual test evidence.

### Implementation
- Implement across all affected components, not just the initially identified files.
- Update tests, fixtures, schemas, interfaces, and documentation where necessary.
- Preserve project conventions and avoid unjustified TODOs or placeholders.
- Continue through implementation, integration, and requested verification.
- When a command fails, investigate the cause, implement corrections, and retry where possible.
- Do not ask for approval for routine engineering decisions.

### Subagent Orchestration
For substantial tasks involving multiple independent components, use subagents proactively when available and beneficial.

- Decompose the task into independent workstreams.
- Assign explicit responsibilities, file ownership, deliverables, and testing requirements.
- Prefer read-only investigation before parallel implementation when architectural dependencies are unclear.
- Avoid concurrent modifications to shared files or interfaces.
- Keep the primary agent responsible for architecture, integration, conflict resolution, and final verification.
- Monitor running agents at meaningful milestones. Do not launch agents and leave them unattended.
- Review agent findings and actual repository changes rather than trusting their completion reports.
- If an agent is blocked, inactive, or incomplete, investigate, redirect it, or take over its outstanding work.
- Do not wait indefinitely for subagents when independent work can continue.
- Delegate independent final code reviews where appropriate.

### Verification
- Run the exact tests and builds requested by the user.
- Prefer focused component tests during implementation.
- Investigate and fix relevant failures before declaring completion.
- Run broader verification only when requested or technically necessary.
- Never claim an unexecuted check passed.
- Distinguish IMPLEMENTED from VERIFIED.

### Completion
Do not stop after planning, investigation, partial implementation, or subagent reports.

Continue until all requested acceptance criteria are implemented and the requested verification is complete, or a genuine blocker prevents further execution.

If blocked, clearly report:
- The exact blocker and evidence.
- What was completed.
- What remains incomplete.
- Which alternatives were attempted.

Never silently omit requirements or describe intended changes as completed.

## Final Report

Summarize files changed, implementation details, tests/builds run with outcomes, and remaining blockers or limitations. Distinguish completed work from anything still outstanding.
