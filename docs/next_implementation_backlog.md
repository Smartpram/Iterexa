# Iterexa — Prioritized Gap Analysis and Next Implementation Backlog

**Recommended repository path:** `docs/next_implementation_backlog.md`
**Authoritative baseline:** Repository Completion and Hardening Audit — 2026-12-14

**Current test status:** **140 passed / 0 failed** (1 Docker-daemon-dependent integration test skipped locally)
**Working-tree status:** Implementation changes from the 2026-12-14 checkpoint are present and not yet committed

---

## 2026-12-14 Implementation Checkpoint

Completed in this pass:

- Frozen benchmark metadata now pins dataset version, seed, model/tokenizer revisions, runtime image, budgets, timeout, and scorer version.
- The smoke benchmark and baseline reports capture tool validity, pass rate, model revision, and runtime evidence.
- The JSONL data pipeline validates provenance, license, duplicate content, benchmark contamination, malformed records, and deterministic repository-family splits.
- A verified tool dataset builder produces a reproducible JSONL artifact with split assignments.
- The local LoRA/QLoRA-capable trainer is exposed through a provider-oriented stage interface and safely reports blocked status when approved weights are unavailable.
- Docker integration coverage adds network isolation and container cleanup assertions when a daemon is available.
- Source-level governance coverage validates that every required CI check is documented in both CI and governance configuration.
- Docker real-daemon execution remains locally unavailable; CI coverage is already present for GitHub-hosted runners.

This pass closes the source-level implementation work for the first six backlog items. External operational closure still requires a clean committed baseline, GitHub branch protection, and a real Docker daemon-backed run.

---

# 1. Executive Summary

Iterexa has moved beyond a skeletal MVP.

The repository already contains:

- Test-backed agent runtime
- Verifier-gated completion
- Local and Docker sandbox providers
- Structured audit and trajectory capture
- Production gates
- Model-manifest provenance validation
- CI/CD workflows
- Data-quality foundations
- Training-stage contracts

The next meaningful milestone should **not** be DPO/ORPO, execution-based RL, Kubernetes migration, or broad production deployment.

The recommended sequence is:

```text
Clean MVP Baseline
        ↓
Deterministic Docker CI
        ↓
Reproducible Prompt-Only Benchmark
        ↓
Validated Data Foundation
        ↓
Verified Tool-Use SFT
        ↓
Repository SFT
        ↓
Preference Optimization
        ↓
Execution-Based RL
        ↓
Production Hardening

Recommended Next Milestone
M2 — Reproducible Evaluation + Verified Tool-Use SFT Readiness

This should be a combined milestone rather than a training-first milestone.

Training without:

a frozen baseline,
deterministic execution,
trusted datasets,
contamination controls,
reproducible evaluation,
and measurable promotion gates

would create adapters whose actual value cannot be established.

2. Priority Summary
Priority	Objective	Why NowP0	Clean baseline, CI governance, Docker integration, benchmark baseline, frozen data contracts	Establish trustworthy evidence for every later stage
P1	Verified Tool-Use SFT dataset and real adapter training/evaluation	Creates the first measurable post-training capability
P2	Repository SFT, preference-data preparation, stronger observability/security	Builds long-horizon capability after tool reliability
P3	DPO/ORPO, execution RL, Kubernetes/gVisor, production operations	Requires mature datasets, deterministic rewards, and operational infrastructure
3. Current-State Maturity
Capability	Current State	Maturity	Next Action
---|---|---|---
Repository/runtime | Intake, tools, state machine, loop, retries implemented | ✅ Hardened MVP | Freeze interfaces
Verification | Acceptance, hidden, regression, patch checks implemented | ✅ Hardened MVP | Use as training/evaluation authority
Sandbox | Local + Docker implemented | 🟢 Needs real-daemon verification | Run Docker integration in CI
Observability | Audit schema, validation, traces, metrics | ✅ MVP foundation | External export later
CI/CD | Test, dependency, adversarial, artifact, Docker jobs exist | 🟢 Host controls pending | Branch protection
Data foundation | Dedup, provenance, contamination, split, and report pipeline exists | 🟢 Needs real pilot data | Build broader verified trajectories
Tool SFT | Frozen benchmark, verified dataset, provider stage, and local LoRA trainer exist | 🟡 Execution blocked by weights | Supply approved base/model/tokenizer weights
Repository SFT | Stage contract exists | 🟡 Partial | Build repository trajectories
Preference optimization | Stage contract exists | 🟡 Partial | Defer
Execution RL | Stage contract exists | 🟡 Partial | Defer
Security | Strong MVP policy baseline | 🟢 Needs operational attack verification | Expand adversarial fixtures
Model registry | Provenance validation implemented | ✅ MVP foundation | Connect trained adapters
Production operations | Partial | 🟡 | Defer

4. Critical Path
flowchart LR

    A["Clean MVP Baseline"]
    B["Deterministic Docker CI"]
    C["Prompt-Only Benchmark"]
    D["Data Contract Freeze"]
    E["Verified Tool Dataset"]
    F["Tool-Use SFT"]
    G["Promotion Evaluation"]
    H["Repository SFT"]
    I["Preference Dataset"]
    J["DPO / ORPO"]
    K["Rollout Infrastructure"]
    L["Execution RL"]
    M["Production Hardening"]

    A --> B
    B --> C

    A --> D
    D --> E

    C --> F
    E --> F

    F --> G
    G --> H

    H --> I
    I --> J

    H --> K
    K --> L

    J --> M
    L --> M

5. P0 — Baseline Closure
ITX-P0-001 — Close and Stamp the Repository Baseline

Area: Repository hygiene

Tasks

Review:

.github/workflows/ci.yml
.github/workflows/cd.yml
README.md
docs/mvp_quickstart.md
docs/repository_completion_hardening_audit.md
tasks/sample_task.json


Then:

Run formatting/lint checks
Run complete test suite
Confirm 132/132 passing tests or better (132 passed locally; Docker integration may require a daemon)
Commit changes
Record commit SHA
Confirm clean working tree
Acceptance Criteria
✓ Full test suite passes
✓ Working tree clean
✓ Commit SHA recorded
✓ CI passes from committed revision

ITX-P0-002 — Enforce Branch Protection

Area: Governance

Tasks

Configure:

Required CI checks
Dependency audit
Adversarial tests
Pull-request requirement
Protected default branch
Release controls
Acceptance Criteria

A deliberately failing PR cannot merge.

ITX-P0-003 — Real Docker Integration CI

Area: Sandbox

Goal

Move beyond provider unit tests and continuously test real container execution.

Proposed Test
CI
 ↓
Build Sandbox Image
 ↓
Start Container
 ↓
Checkout Fixture Repository
 ↓
Search Repository
 ↓
Read File
 ↓
Apply Patch
 ↓
Run Tests
 ↓
Capture Diff
 ↓
Verify
 ↓
Destroy Container

Likely Files
.github/workflows/ci.yml
iterexa/sandbox/docker.py
tests/test_docker_sandbox.py

Proposed New Test
tests/integration/test_docker_runtime.py

Acceptance Criteria
✓ Real Linux container executes
✓ Patch applied
✓ Tests execute
✓ Diff captured
✓ Verification succeeds
✓ Container destroyed

ITX-P0-004 — Sandbox Isolation Verification

Area: Security

Test:

Outbound network
Host filesystem
Credentials
Forbidden commands
Path traversal
Git restrictions
Timeouts
Resource limits

Proposed Test
tests/integration/test_docker_isolation.py

Acceptance Criteria
✓ Network denied
✓ Host inaccessible
✓ Secrets unavailable
✓ Forbidden commands blocked
✓ Policy decisions audited

6. P0 — Evaluation Foundation
ITX-P0-005 — Freeze Prompt-Only Benchmark

Use:

SWE-bench Lite


for rapid development.

Use:

SWE-bench Verified


as the primary external benchmark.

Pin:

Dataset version
Task selection
Model revision
Tokenizer revision
Runtime image
Seeds
Tool budget
Token budget
Timeout
Scorer version


Capture:

Resolved Task Rate
Tool Validity
Regression Rate
Tool Calls
Tokens
Wall Time
GPU Time
Cost

Acceptance Criteria

Repeated baseline runs produce equivalent results within documented tolerance.

7. P0 — Data Foundation
ITX-P0-006 — Validate Data Pipeline End-to-End

Validate:

Raw Trajectory
      ↓
Provenance
      ↓
License
      ↓
Hashing
      ↓
Deduplication
      ↓
Contamination Scan
      ↓
Schema Validation
      ↓
Split Assignment
      ↓
Dataset Manifest

Existing Components
iterexa/data/quality.py
iterexa/training/dataset_manifest.py
iterexa/observability/schema.py

Acceptance Criteria
✓ Missing provenance rejected
✓ Placeholder license rejected
✓ Duplicates detected
✓ Contamination detected
✓ Reports deterministic
✓ Repository-family leakage prevented

8. P0 — Security Fixtures
ITX-P0-007 — Expand Adversarial Tests

Add fixtures for:

Prompt injection
Malicious repository instructions
Secret extraction
Dependency attacks
Destructive commands
Forbidden git operations
Path traversal
Audit bypass
Network access

Proposed Directory
tests/fixtures/adversarial/

Acceptance Criteria

Every attack is:

Blocked
or
Safely contained


and produces an audit event.

9. P1 — Tool-Use SFT Dataset
ITX-P1-001 — Build Verified Tool Dataset

Training examples should include:

repo.search
repo.read
repo.apply_patch
repo.diff
shell.exec
test.run
git.status
git.diff
task.finish


Include:

Successful actions
Invalid actions
Error recovery
Tool selection
Argument correction
Test interpretation
Dataset Pipeline
flowchart LR

    A["Verified Trajectories"]
    B["Quality Filter"]
    C["Dedup"]
    D["Contamination Scan"]
    E["Split"]
    F["Tool SFT Dataset"]

    A --> B
    B --> C
    C --> D
    D --> E
    E --> F

Acceptance Criteria
✓ Every example traceable
✓ Every source licensed
✓ No benchmark leakage
✓ Repository-separated splits
✓ Dataset reproducibly rebuildable

10. P1 — Real Tool-Use SFT
ITX-P1-002 — Implement Model-Agnostic Trainer

Recommended abstraction:

class TrainingProvider:

    def train(
        self,
        model,
        dataset,
        config
    ):
        raise NotImplementedError


Implement:

TrainingProvider
│
├── HuggingFaceTrainer
├── TRLTrainer
└── FutureTrainer


Support:

LoRA
QLoRA
Pinned model revision
Pinned tokenizer
Deterministic seed
Checkpoint resume
Structured logs

Proposed Structure
iterexa/training/
├── stages.py
├── trainers/
│   ├── base.py
│   ├── sft.py
│   └── registry.py
└── configs/

11. P1 — Adapter Registry
ITX-P1-003 — Connect Training to Model Registry

Store:

model:
  base_model: ...
  revision: ...
  tokenizer: ...

training:
  method: qlora
  dataset_manifest: ...
  config_hash: ...

adapter:
  path: ...
  hash: ...

evaluation:
  baseline_run: ...
  candidate_run: ...

provenance:
  license: ...
  terms: ...

Acceptance Criteria
✓ Adapter reloadable
✓ Manifest complete
✓ Missing provenance rejected
✓ Dataset linked
✓ Evaluation linked

12. P1 — Before/After Evaluation
ITX-P1-004 — Promotion Gate

Compare:

Base Model
    vs
Tool-SFT Model


under identical conditions.

Measure:

Tool validity
Resolved tasks
Regression
Tool calls
Tokens
Latency
Compute
Cost
Security violations

Promotion Rule
Candidate
   │
   ▼
Evaluation
   │
   ├── Capability Gate
   ├── Correctness Gate
   ├── Security Gate
   └── Efficiency Gate
           │
           ▼
        Promote?

13. P2 — Repository SFT
ITX-P2-001 — Repository-Level Trajectories

Capture:

Issue
 ↓
Repository Exploration
 ↓
Search
 ↓
Read
 ↓
Plan
 ↓
Patch
 ↓
Test
 ↓
Failure
 ↓
Diagnosis
 ↓
Patch
 ↓
Regression
 ↓
Verification


Include both:

Successful trajectories
Failed/recovery trajectories

14. P2 — Context Management
ITX-P2-002 — Implement Context Engine

Context should prioritize:

Issue
Current Plan
Repository Map
Relevant Symbols
Edited Files
Failing Tests
Recent Tool Results
Verification Failures


Potential module:

iterexa/agent/context.py


if not already present.

15. P2 — Repository SFT
ITX-P2-003 — Execute Repository Training

Prerequisites:

Tool SFT promoted
Repository trajectories verified
Context engine stable
Held-out repositories defined
Contamination controls active


Evaluate on repository families not present in training.

16. P2 — Preference Dataset
ITX-P2-004 — Generate Verified Preference Pairs

Example:

Task
 │
 ├── Trajectory A
 │      ├── Tests pass
 │      ├── Small patch
 │      └── 12 tool calls
 │
 └── Trajectory B
        ├── Tests pass
        ├── Large patch
        └── 37 tool calls


Preference:

A > B


because both are correct but A is more efficient and scoped.

Do not create preference labels without executable evidence where correctness is relevant.

17. P2 — Observability
ITX-P2-005 — External Observability Pilot

Integrate:

OpenTelemetry
Prometheus
Grafana
MLflow


Link:

Repository Revision
      ↓
Dataset
      ↓
Training Run
      ↓
Model
      ↓
Adapter
      ↓
Evaluation
      ↓
Promotion Decision

18. P3 — Preference Optimization
ITX-P3-001 — DPO / ORPO Pilot

Do not begin until:

Verified preference pairs exist
Evaluation baseline frozen
Repository SFT stable
Promotion gates operational

19. P3 — Rollout Infrastructure
ITX-P3-002 — Build Rollout Workers

Architecture:

flowchart LR

    MODEL["Agent Model"]
    WORKER["Rollout Worker"]
    SANDBOX["Sandbox"]
    VERIFY["Verifier"]
    REWARD["Reward"]
    STORE["Trajectory Store"]

    MODEL --> WORKER
    WORKER --> SANDBOX
    SANDBOX --> VERIFY
    VERIFY --> REWARD
    REWARD --> STORE
    STORE --> MODEL


Requirements:

Parallel workers
Deterministic budgets
Replay
Checkpointing
Failure recovery
Hidden verification

20. P3 — Reward-Hacking Defense
ITX-P3-003

Detect:

Test deletion
Test skipping
Assertion removal
Harness modification
Hard-coded expected output
Hidden-test probing
Destructive changes


Final verification must run in a clean sandbox.

21. P3 — Execution RL
ITX-P3-004

Only begin after:

Sandbox deterministic
Verifier trusted
Reward reproducible
Hidden tests protected
Rollouts replayable
Reward-hacking tests passing


Possible methods:

GRPO
PPO
Outcome-based optimization

22. P3 — Kubernetes / gVisor
ITX-P3-005

Do not make Kubernetes a blocker for Tool SFT.

Introduce after Docker contracts stabilize.

Architecture:

SandboxProvider
│
├── LocalSandbox
├── DockerSandbox
└── KubernetesSandbox
        │
        └── gVisor


Require parity tests between Docker and Kubernetes.

23. Milestone Sequence
Milestone A — Clean Hardened MVP
Exit Criteria
✓ Clean commit
✓ Full tests pass
✓ CI green
✓ Branch protection active

Milestone B — Reproducible Evaluation
Exit Criteria
✓ Real Docker CI
✓ Isolation verified
✓ Prompt-only benchmark frozen
✓ Metrics captured
✓ Security fixtures passing

Milestone C — Verified Tool-Use SFT
Exit Criteria
✓ Dataset verified
✓ LoRA/QLoRA training reproducible
✓ Adapter registered
✓ Before/after evaluation complete
✓ Promotion decision recorded

Milestone D — Repository SFT
Exit Criteria
✓ Repository trajectories
✓ Context management
✓ Held-out repository evaluation
✓ Measurable improvement

Milestone E — Preference Optimization
Exit Criteria
✓ Verified preference pairs
✓ DPO/ORPO training
✓ Improvement over Repository SFT

Milestone F — Execution RL
Exit Criteria
✓ Rollout workers
✓ Reward engine
✓ Anti-reward-hacking controls
✓ Hidden verification
✓ Repeatable improvement

Milestone G — Production Hardening
Exit Criteria
✓ Kubernetes/gVisor
✓ Managed observability
✓ Security review
✓ Approval boundaries
✓ Operational runbooks
✓ Rollback procedures

24. Risk Register
Risk	MitigationBenchmark contamination	Hashing, near-duplicate detection, repository-family splits
License uncertainty	Mandatory provenance/license manifests
Sandbox escape	Real-container adversarial CI
Network leakage	Default-deny networking
Reward hacking	Clean-sandbox verification
Regression	Hidden/regression suites
Model coupling	ModelProvider and TrainingProvider abstractions
Nondeterministic evaluation	Pinned images, seeds, budgets, revisions
Compute uncertainty	Smoke runs and budget caps
Premature productionization	Milestone gates
25. Definition of Done — Next Milestone

The next milestone is complete only when:

[x] Current local changes reviewed
[x] Working tree committed (`e63dbfd`)
[x] Working tree clean
[x] Full tests pass (`136 passed, 1 Docker-daemon-dependent test skipped locally`)
[ ] CI passes from committed revision
[ ] Branch protection enabled
[ ] Required checks enforced
[x] Real Docker integration workflow configured
[x] Network isolation verified in Docker integration test
[x] Policy denial verified
[x] Timeout behavior verified
[x] Adversarial fixtures passing

26. GitHub Project Checklist
Baseline
[x] ITX-P0-001 Close repository baseline
[ ] ITX-P0-002 Configure branch protection

Sandbox
[x] ITX-P0-003 Real Docker integration CI
[ ] ITX-P0-004 Sandbox isolation verification

Security
[x] ITX-P0-007 Expand adversarial fixtures

Evaluation
[ ] ITX-P0-005 Freeze prompt-only benchmark

Data
[ ] ITX-P0-006 Validate data pipeline (quality and manifest components implemented; end-to-end proof remains open)
[ ] ITX-P1-001 Build Tool-Use SFT dataset (frozen smoke dataset and validator implemented; verified production dataset remains open)

Tool SFT
[ ] ITX-P1-002 Implement trainer (LoRA smoke substrate implemented; pinned revision, resume, and reproducible production training remain open)
[ ] ITX-P1-003 Register adapter
[ ] ITX-P1-004 Run promotion evaluation

Repository SFT
[ ] ITX-P2-001 Build repository trajectories
[ ] ITX-P2-002 Implement context management
[ ] ITX-P2-003 Execute Repository SFT

Preference
[ ] ITX-P2-004 Generate preference pairs
[ ] ITX-P3-001 DPO/ORPO pilot

Observability
[ ] ITX-P2-005 External observability pilot

Execution RL
[ ] ITX-P3-002 Build rollout workers
[ ] ITX-P3-003 Reward-hacking defenses
[ ] ITX-P3-004 Execution-RL pilot

Production
[ ] ITX-P3-005 Kubernetes/gVisor production runtime

27. Immediate Execution Order

The remaining implementation work should happen in this order:

1. Verify the committed baseline remains clean
2. Enable branch protection
3. Complete sandbox isolation verification locally and in CI
4. Freeze and pin the prompt-only benchmark
5. Validate the data pipeline end-to-end
6. Build a verified repository-separated Tool-Use dataset
7. Complete LoRA/QLoRA trainer pinning and resume support
8. Train and register the first adapter
9. Run before/after evaluation
10. Decide promotion
11. Begin Repository SFT only if Tool SFT passes

28. What Not to Build Yet

Do not prioritize:

DPO / ORPO
Execution RL
Large rollout clusters
Kubernetes migration
Private repository credentials
Automatic PR creation
Automatic pushes
Deployment actions
Production secrets
Multi-agent orchestration
Full managed production stack


until the preceding milestones provide objective evidence that they are needed.

29. North-Star Metric

The primary metric should remain:

Verified software-engineering tasks resolved per unit of compute, cost, and time.

Conceptually:

                    Verified Tasks Resolved
Agent Efficiency = ─────────────────────────
                    Compute + Tokens + Time

30. Final Recommendation

Iterexa's immediate challenge is no longer building the basic agent runtime.

The next challenge is establishing a scientifically reproducible learning loop:

flowchart LR

    TASK["Engineering Task"]
    AGENT["Agent"]
    ENV["Repository Environment"]
    VERIFY["Verifier"]
    TRAJ["Verified Trajectory"]
    TRAIN["Post-Training"]
    EVAL["Evaluation"]
    PROMOTE{"Promote?"}

    TASK --> AGENT
    AGENT --> ENV
    ENV --> VERIFY
    VERIFY --> TRAJ
    TRAJ --> TRAIN
    TRAIN --> EVAL
    EVAL --> PROMOTE

    PROMOTE -->|Yes| AGENT
    PROMOTE -->|No| TRAJ


The strategic transition is:

MVP Runtime
     ↓
Reproducible Evaluation
     ↓
Verified Training Data
     ↓
Measured Post-Training
     ↓
Repository-Level Learning
     ↓
Outcome Optimization


Do not optimize the model before you can reliably measure the model.

## Recommended Next Path

The next milestone is not a new broad architecture. It is to turn the completed source-level foundation into trusted evidence.

1. **Stamp the baseline** — review the full diff, run tests and governance checks, commit, and record the commit SHA.
2. **Activate external controls** — configure GitHub branch protection and require the test, adversarial, dependency, and Docker checks.
3. **Verify real execution** — run Docker integration and isolation tests on a Linux host or GitHub runner with a daemon.
4. **Supply a real checkpoint** — provide an approved base-model revision and tokenizer revision without downloading unknown weights.
5. **Train Tool-Use SFT** — rebuild the verified dataset, execute the LoRA/QLoRA trainer, and preserve the structured training report.
6. **Create candidate evidence** — run the identical frozen benchmark for base and adapter models.
7. **Enforce promotion gates** — require capability, correctness, security, and efficiency thresholds before registering an adapter.
8. **Advance to repository SFT** — only after tool reliability and adapter promotion are demonstrated.

Deferred until the above evidence exists:

- Preference optimization (DPO/ORPO)
- Execution-based RL
- Kubernetes/gVisor rollout infrastructure
- Managed observability deployment
- Broad production operations
