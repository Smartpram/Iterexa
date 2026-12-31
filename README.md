# Iterexa

**Iterate. Execute. Verify. Improve.**

Iterexa is a model-agnostic, execution-grounded framework for building AI coding assistants that do more than generate code. It helps software agents understand repositories, select structured tools, modify worktrees, execute tests, respond to failures, and produce verified patches.

The project combines a runnable agent runtime with repository operations, sandboxed execution, verification, observability, data-quality foundations, and a model post-training roadmap.

> **Current position:** Iterexa has a working MVP runtime and test-backed foundations. Production post-training, repository-scale specialization, and enterprise deployment remain in development.

## Our Vision

Software teams should be able to use AI assistance without treating AI output as the final authority.

General-purpose coding assistants can be useful, but organizations often work with specialized languages, internal tools, custom repositories, and domain-specific engineering workflows. Iterexa is designed to make those environments accessible to adaptable AI agents.

The long-term vision is to provide an extensible framework that can transform foundation models into execution-grounded software-engineering agents. These agents should be able to:

- Learn how a repository is organized.
- Follow repeatable, auditable development workflows.
- Use approved tools rather than inventing direct system operations.
- Build and test changes in isolated environments.
- Diagnose evidence from real failures.
- Keep improving through measured training and promotion gates.

Iterexa is not intended to be a coding-model wrapper. It is intended to become an execution and evaluation platform for specialized coding assistants.

## The Problem We Are Solving

AI-assisted development currently presents several practical challenges:

- **Generated code is not automatically correct.** A fluent answer may compile, fail tests, regress behavior, or omit repository conventions.
- **General models do not know every development environment.** Specialized languages, internal APIs, build systems, and team-specific workflows require adaptation.
- **Repository context is difficult to use safely.** Large codebases require bounded search, file access, patch controls, and auditable actions.
- **Custom tools are rarely integrated consistently.** Organizations need structured tool calls, permission boundaries, and deterministic execution paths.
- **Automation lacks operational trust.** AI changes should be measured against executable evidence, not the model's own confidence.

Iterexa addresses these challenges by making repository interaction, execution, verification, and model improvement part of one connected system.

## Introducing Iterexa

Iterexa provides a model-agnostic agent platform built around one core principle:

> The model proposes an action. The environment executes it. The verifier determines whether the result is valid.

That principle gives Iterexa a practical foundation for responsible automation:

- An agent receives a software task.
- A model proposes a structured repository action.
- Tool policy validates the action before execution.
- The repository or sandbox runs the action.
- Tests, hidden checks, regression checks, and patch validation determine the outcome.
- Trajectories and audit events capture the evidence for review and training.

## Key Capabilities

| Capability                              | What It Enables                                                                                        | Status            |
| --------------------------------------- | ------------------------------------------------------------------------------------------------------ | ----------------- |
| **Repository operations**               | Search repositories, read bounded file ranges, apply patches, inspect diffs, and list repository files | ✅ Available      |
| **Structured tool execution**           | Dispatch approved tools with validated action shapes and arguments                                     | ✅ Available      |
| **Agent runtime**                       | Run a bounded agent loop with retry, wall-clock, trajectory, and verification controls                 | ✅ Available      |
| **Local and Docker execution**          | Run tool actions locally or inside a Docker sandbox provider                                           | ✅ Available      |
| **Verifier-gated completion**           | Require acceptance, hidden, regression, and patch verification before accepting work                   | ✅ Available      |
| **OpenAI-compatible model integration** | Connect models through an OpenAI-compatible chat/tool-call provider interface                          | ✅ Available      |
| **Auditing and observability**          | Capture JSONL audit events, trajectories, metrics, traces, and run manifests                           | ✅ Available      |
| **Security policy**                     | Allowlist tools and shell commands, block forbidden Git operations, and restrict repository paths      | ✅ Available      |
| **Data-quality pipeline**               | Check provenance, licenses, duplication, contamination, malformed records, and deterministic splits    | ✅ Available      |
| **LoRA/QLoRA training foundation**      | Define SFT stages, validate datasets, run local LoRA experiments, and generate structured reports      | 🚧 In Development |
| **Promotion evaluation**                | Compare candidates against base models with capability, correctness, security, and efficiency gates    | 🚧 In Development |
| **Repository-level SFT**                | Learn complete repository workflows from verified trajectories                                         | 🗺️ Planned        |
| **Preference optimization**             | Improve safe, minimal, and efficient behavior through DPO or ORPO                                      | 🗺️ Planned        |
| **Execution-based RL**                  | Optimize agents using executable rewards from tests and verification                                   | 🗺️ Planned        |

## How It Works

```mermaid
flowchart LR
    Request[Software task] --> Understand[Interpret issue and repository context]
    Understand --> Propose[Model proposes a structured action]
    Propose --> Policy[Validate tool and arguments]
    Policy --> Execute[Repository or sandbox execution]
    Execute --> Verify[Tests, checks, and patch validation]
    Verify -->|Pass| Complete[Accepted result and evidence]
    Verify -->|Fail| Diagnose[Capture failure and retry]
    Diagnose --> Propose
```

The workflow separates model intent from environmental authority:

1. **Understand the task** — Read the issue payload and repository context.
2. **Choose an action** — The model proposes a structured tool call.
3. **Enforce policy** — Tool names, arguments, paths, and shell operations are validated.
4. **Execute safely** — Actions run locally or inside an isolated Docker sandbox.
5. **Verify the result** — Acceptance, hidden, regression, and patch checks determine success.
6. **Record evidence** — Trajectories, audit events, metrics, and manifests preserve reproducibility.

## Real-World Use Cases

### Understand an unfamiliar codebase

Available tool primitives allow an agent to search symbols, read relevant files, follow repository structure, and ground recommendations in the actual worktree.

### Execute repetitive repository maintenance

Iterexa can structure repeated workflows such as configuration updates, mechanical refactoring, test execution, and patch inspection. These workflows remain subject to policy and verification.

### Diagnose test failures

The runtime can connect repository actions to acceptance and regression commands, allowing a model to respond to evidence rather than guessing from the issue alone.

### Apply and review code changes

Repository patch tools and diff capture provide a constrained path from analysis to code modification and verification.

### Build domain-specific coding assistants

The model-agnostic provider, training contracts, tool protocol, and evaluator are intended to support organization-specific models and specialized development workflows.

### Support specialized environments

The long-term roadmap includes additional languages, custom tools, domain-specific repositories, and more sophisticated coding workflows. These capabilities are **planned**, not yet complete.

## What Makes Iterexa Different

Iterexa's intended differentiators are structural, not claims of superiority:

- **Execution grounds correctness.** The runtime verifies patches with executable evidence.
- **Tools define the action boundary.** Models do not receive unrestricted operating-system manipulation.
- **Repository context is bounded and observable.** Searches, reads, patches, commands, and results are captured as structured events.
- **Model specialization is measurable.** Training data and candidate models are evaluated through reproducible benchmarks and promotion gates.
- **Security is part of the lifecycle.** Tool policy, sandbox controls, model provenance, audit validation, and promotion security gates are built into the platform story.
- **The architecture is model-agnostic.** Runtime tools, evaluation, and training contracts are intended to support more than one foundation model family.

## Continuous Security Boundary

Iterexa separates untrusted repository content, model proposals, deterministic authorization, isolated execution, independent verification, and human approval:

```mermaid
flowchart LR
    Repo[Untrusted repository content] --> Model[Model provider]
    Task[Task and configuration] --> Model
    Model --> Proposal[Model action proposal]
    Proposal --> Policy[Deterministic policy enforcement]
    Policy -->|Authorized| Sandbox[Isolated sandbox or local provider]
    Sandbox --> Verify[Independent verification]
    Verify --> Security[Security gate]
    Security --> Evidence[Audit and evidence]
    Evidence --> Approval[Human approval]

    Repo -. instructions treated as data .-> Model
```

Prompt-injection detection is not the sole security boundary. Repository content may influence model output, but authorization is enforced independently before tools execute. Enterprise security guidance recommends instruction/data separation, least privilege, action validation, monitoring, and regular adversarial testing.

Secure patch acceptance is an MVP capability: functional verification remains necessary, and an independent deterministic security gate evaluates added patch lines and patch scope. Sensitive actions require signed exact-action human approval. A model-independent emergency stop can block subsequent actions, and hash-linked audit records can detect broken links but require independent anchoring to detect malicious rewrites or truncation. Continuous AI red-teaming remains a permanent CI and release regression discipline. A maintained comprehensive scanner and identity-provider-backed approval service remain future integrations.

See [Continuous Security Requirements](docs/continuous_security_requirements.md) for the implementation-ready security specification.

## Architecture at a Glance

```mermaid
flowchart TB
    UI[Task and configuration input] --> Intake[Issue intake and schema validation]
    Intake --> Orchestrator[Agent orchestration]
    Orchestrator --> Model[Model provider]
    Model --> Policy[Structured tool and policy validation]
    Policy --> Tools[Repository tools and execution providers]
    Tools --> Sandbox[Local or Docker sandbox]
    Sandbox --> Verifier[Acceptance, hidden, regression, and patch verification]
    Verifier --> Evidence[Trajectories, audits, metrics, and manifests]
    Evidence --> Gates[Benchmark and promotion gates]
    Gates --> Training[Dataset and model specialization pipeline]
```

The repository currently contains:

- Task and payload contracts.
- Agent state, loop, orchestration, and retry behavior.
- Structured repository tools and policy validation.
- Local and Docker sandbox providers.
- A model-provider abstraction and OpenAI-compatible adapter.
- Verification and patch reporting.
- Trajectory, audit, metrics, tracing, and manifest components.
- Data-quality and training-stage foundations.
- CI/CD, dependency audit, adversarial testing, and artifact workflows.

## Getting Started

### Prerequisites

- Windows PowerShell or another Python-compatible environment.
- Python 3.11 or newer.
- A virtual environment.
- Docker only for the sandbox mode.

### Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -e .[dev]
```

Docker builds use:

```powershell
docker build -t iterexa-dev-sandbox:latest -f iterexa/sandbox/images/Dockerfile .
```

### Run a local task

```powershell
.\.venv\Scripts\python.exe -m iterexa `
  --task tasks/sample_task.json `
  --repo . `
  --trajectory-root .trajectories
```

### Run with audit and verification evidence

```powershell
.\.venv\Scripts\python.exe -m iterexa `
  --task tasks/sample_task.json `
  --repo . `
  --max-retries 1 `
  --audit-log .audit/events.jsonl `
  --write-manifest `
  --manifest-root .model_registry `
  --require-gates-pass
```

### Run through Docker

```powershell
.\.venv\Scripts\python.exe -m iterexa `
  --task tasks/sample_task.json `
  --mode sandbox `
  --docker-image iterexa-dev-sandbox:latest `
  --trajectory-root .trajectories
```

Docker sandbox mode requires a running Docker daemon.

### Validate an audit log

```powershell
.\.venv\Scripts\python.exe -m iterexa --validate-audit-log .audit/events.jsonl
```

### Run tests

```powershell
.\.venv\Scripts\python.exe -m pytest
```

For timeout tuning, strict audit validation, and detailed exit behavior, see [docs/mvp_validation.md](docs/mvp_validation.md).

## Current Development Status

The MVP runtime foundation is implemented and test-backed:

- The local test suite passes; one Docker integration test is skipped without a running Docker daemon.
- Local and Docker sandbox providers exist.
- Hidden and regression verification is task-configurable.
- Audit and trajectory outputs are supported.
- Model manifests include provenance validation.
- CI workflows cover tests, dependency auditing, adversarial policy tests, Docker integration, and artifacts.

Training and evaluation are not yet production-ready:

- The Tool-Use SFT harness includes supervised-loss and LoRA-gradient diagnostics and completed a 20-step GPT-2 124M smoke run.
- Training diagnostics report initial/final loss of 2.7624/2.5656, with 87 supervised tokens and 96 LoRA gradient-updated tensors.
- The tiny-overfit gate passed, improving loss from 3.2632 to 0.0113.
- The base and GPT-2 LoRA candidate both score 0/5 on the frozen benchmark, so capability, correctness, and security promotion gates remain blocked.
- Repository SFT remains blocked until a Tool-Use SFT candidate passes capability, correctness, security, and efficiency gates.
- Branch-protection settings, real Docker daemon verification, and external production infrastructure remain operational prerequisites.

The full assessment is available in [docs/repository_completion_hardening_audit.md](docs/repository_completion_hardening_audit.md).

## Product Roadmap

### Phase 1 — Foundation

Build and harden repository intake, task execution, tool policy, sandbox execution, verification, auditing, and a prompt-only baseline.

**Status:** MVP foundation implemented; operational hardening continues.

### Phase 2 — Intelligent Tool Use

Strengthen structured tool calls, error recovery, argument correction, test interpretation, and deterministic evaluation.

**Status:** Core components available; benchmark and tool-use data coverage continue to mature.

### Phase 3 — Model Specialization

Build reliable SFT datasets, LoRA/QLoRA training, model benchmarking, model manifests, and promotion gates.

**Status:** Training foundations exist; real instruction-tuned model promotion has not passed.

### Phase 4 — Advanced Repository Intelligence

Support complete repository trajectories, multi-file reasoning, deeper debugging, repository-level SFT, and preference optimization.

**Status:** Planned after Tool-Use SFT promotion evidence is established.

### Phase 5 — Extensible AI Development Platform

Support specialized languages, custom tools, organization-specific workflows, domain agents, managed deployment, and enterprise governance.

**Status:** Long-term vision.

The prioritized backlog is documented in [docs/next_implementation_backlog.md](docs/next_implementation_backlog.md).

## Technology Stack

| Area                 | Technology                                                           |
| -------------------- | -------------------------------------------------------------------- |
| Language             | Python 3.11+                                                         |
| Testing              | pytest                                                               |
| Model integration    | OpenAI-compatible provider interface                                 |
| Training foundations | PyTorch, Hugging Face Transformers, PEFT/LoRA, Accelerate, datasets  |
| Sandbox              | Docker, local repository tools                                       |
| Auditing             | Versioned JSONL audit schema and trajectory JSON                     |
| Packaging            | setuptools and pyproject.toml                                        |
| CI/CD                | GitHub Actions, dependency audit, adversarial tests, artifact builds |

Technology availability does not imply that all roadmap stages are production-complete.

## Documentation

- [MVP validation runbook](docs/mvp_validation.md)
- [MVP quickstart](docs/mvp_quickstart.md)
- [Tool-use smoke experiment](experiments/tool-smoke-v1/README.md)
- [Continuous security requirements](docs/continuous_security_requirements.md)
- [Repository completion and hardening audit](docs/repository_completion_hardening_audit.md)
- [Prioritized implementation backlog](docs/next_implementation_backlog.md)
- [Governance and release controls](docs/governance.md)
- [Migration posture](docs/migrations.md)
- [Vulnerability disclosure policy](SECURITY.md)

## Contributing

The repository includes tests and governance guidance, but a formal contribution guide or contribution policy is not yet present. Proposed changes should preserve verifier-gated behavior, security policy, audit compatibility, and test coverage.

There is currently no license file in the repository. License and redistribution terms should be clarified before external reuse or publication.
