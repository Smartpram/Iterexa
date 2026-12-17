# Iterexa MVP — Implementation Status

Iterexa is a model-agnostic, execution-grounded autonomous software-engineering agent platform.

This workspace currently provides the runnable MVP runtime foundation:

- Structured repository tools and policy validation
- Local and Docker sandbox execution providers
- Verifier-gated task completion
- OpenAI-compatible model-provider adapter
- Trajectory, JSONL audit, and model manifest outputs
- Strict audit-log validation mode for task runs
- Task retries and wall-clock budgets
- Acceptance retry telemetry (attempts and cumulative backoff)
- MVP production gates
- Frozen tool-use smoke benchmark metadata and exact-action scoring
- Reproducible data-quality reports, duplicate/contamination checks, and repository-family split assignment
- Verified tool-dataset builder and provider-oriented SFT stage
- Local LoRA trainer with explicit blocked status until approved model weights are available

## Current checkpoint — 2026-12-14

The GPT-2 124M base checkpoint and tokenizer were acquired from the public Azure GPT-2 source, converted to a local PyTorch checkpoint, and used for a real CPU LoRA smoke run.

- Base: GPT-2 124M, 124,439,808 parameters
- Source revision: `openai-gpt2-124m-azure-20201202`
- Tiny-overfit gate: passed; loss improved from 3.2632 to 0.0113 (99.65%)
- 20-step LoRA run: completed; initial/final loss 2.7624/2.5656, 87 supervised tokens, 96 gradient-updated tensors
- Identical benchmark: base 0/5 passed; adapter 0/5 passed
- Promotion status: blocked by capability and correctness; security also blocked empty tool output
- Repository SFT: blocked until capability, correctness, security, and efficiency gates pass

Validation currently reports 140 passing tests, with only the Docker real-daemon test skipped locally.

The next path is:

1. Diagnose the zero-loss training result and improve dataset encoding or tokenization.
2. Obtain a larger or instruction-compatible checkpoint if GPT-2 cannot generate structured tool calls reliably.
3. Rerun base-versus-adapter benchmark evaluation under identical conditions.
4. Promote only when all capability, correctness, security, and efficiency gates pass.
5. Move to repository-level trajectories only after promotion.

## Run the MVP

```powershell
# Build the sandbox image
docker build -t iterexa-dev-sandbox:latest -f iterexa/sandbox/images/Dockerfile .

# Run a local acceptance task
.\.venv\Scripts\python.exe -m iterexa --task tasks/sample_task.json --repo . --trajectory-root .trajectories

# Run with audit, manifest, retries, and strict gates
.\.venv\Scripts\python.exe -m iterexa --task tasks/sample_task.json --repo . --max-retries 1 --audit-log .audit/events.jsonl --write-manifest --manifest-root .model_registry --require-gates-pass

# Enforce audit validation as part of the task run
.\.venv\Scripts\python.exe -m iterexa --task tasks/sample_task.json --repo . --audit-log .audit/events.jsonl --strict-audit

# Validate an audit JSONL file against descriptor metadata
.\.venv\Scripts\python.exe -m iterexa --validate-audit-log .audit/events.jsonl

# Run tests
.\.venv\Scripts\python.exe -m pytest
```

See [docs/mvp_validation.md](docs/mvp_validation.md) for the validation runbook.

> Hidden and regression verification is task-configurable. Local and Docker verifiers execute configured suites and require them to pass along with acceptance and patch validation.

## Legacy Design Draft

The following content is retained as historical architecture material. It contains Mermaid placeholders and conversion artifacts and is not the implementation status or authoritative API contract. Use the MVP sections and documents above for current behavior.

# Model-Agnostic Post-Training Platform for Autonomous Software Engineering Agents

> **Working project name:** Iterexa
> **Tagline:** Iterate. Execute. Verify. Improve.

## 1. Vision

Iterexa is a model-agnostic post-training and runtime platform for transforming foundation models into autonomous software-engineering agents.

The platform is designed to support models such as:

- Gemma
- Qwen
- Llama
- Mistral
- DeepSeek
- Phi
- Future open-weight models

The objective is not simply to train a model to generate code.

The objective is to train models to perform the complete software-engineering loop:

```text
Understand
↓
Explore Repository
↓
Plan
↓
Modify Code
↓
Build / Execute
↓
Test
↓
Diagnose Failure
↓
Iterate
↓
Verify
↓
Produce Validated Patch
```

2. Core Principle
   The fundamental design principle is:
   The model proposes actions. The environment executes them. The verifier determines whether the result is correct.
   The model should never be the final authority on whether its own solution works.
   Correctness comes from executable evidence:
   compilation
   tests
   regression tests
   static analysis
   type checking
   security checks
   hidden tests
   patch validation
3. High-Level Architecture
   Mermaid diagram
4. Complete Platform Architecture
   Mermaid diagram
5. Training Architecture
   The runtime and training environments should use the same tool protocol and sandbox contract.
   Mermaid diagram
6. Post-Training Pipeline
   Plain Text
   Foundation Model
   │
   ▼
   ┌──────────────────────┐
   │ Tool-Use SFT │
   │ │
   │ Learn: │
   │ - search │
   │ - read │
   │ - patch │
   │ - shell │
   │ - tests │
   └──────────┬───────────┘
   │
   ▼
   ┌──────────────────────┐
   │ Repository SFT │
   │ │
   │ Learn: │
   │ - issue analysis │
   │ - repo navigation │
   │ - debugging │
   │ - multi-file edits │
   └──────────┬───────────┘
   │
   ▼
   ┌──────────────────────┐
   │ Preference Training │
   │ │
   │ Prefer: │
   │ - smaller patches │
   │ - safer actions │
   │ - better plans │
   │ - fewer tool calls │
   └──────────┬───────────┘
   │
   ▼
   ┌──────────────────────┐
   │ Execution-Based RL │
   │ │
   │ Reward: │
   │ - tests pass │
   │ - build passes │
   │ - no regressions │
   │ - issue resolved │
   └──────────┬───────────┘
   │
   ▼
   Autonomous SWE Agent
7. Training Curriculum
   Stage Training Objective Required
   Stage 0 Prompt-only baseline Yes
   Stage 1 Tool-use SFT Yes
   Stage 2 Repository trajectory SFT Yes
   Stage 3 Preference optimization Recommended
   Stage 4 Execution-based RL Recommended
   Stage 5 Domain adaptation Optional
   Stage 6 Full fine-tuning Optional
   Recommended progression:
   Plain Text
   Tool Microtasks
   ↓
   Single File Fix
   ↓
   Test Failure Repair
   ↓
   Multi-File Issue
   ↓
   Repository Navigation
   ↓
   Long-Horizon Debugging
   ↓
   Full SWE Issue Resolution
8. Agent Runtime Loop
   Mermaid diagram
9. Agent Loop Pseudocode
   Python
   def solve(task, sandbox, model, policy):

state = initialize_state(task)

sandbox.checkout(
repository=task.repository,
commit=task.base_commit
)

while state.steps < task.max_steps:

context = build_context(
issue=task.issue,
plan=state.plan,
repository_map=state.repository_map,
failures=state.failures,
recent_actions=state.recent_actions
)

decision = model.next_action(
context=context,
tools=TOOLS
)

action = policy.validate(decision.action)

if not action.allowed:
state.record_policy_failure(action)
continue

observation = sandbox.execute(action)

state.record(
action=action,
observation=observation
)

if observation.failed:

state.failures.append(
classify_failure(observation)
)

state.plan = revise_plan(state)

continue

if action.tool == "task.finish":

verification = verify_solution(
sandbox=sandbox,
task=task
)

if verification.passed:

return create_solution(
state,
verification
)

state.record_verification_failure(
verification
)

return incomplete_solution(state)

10. Tool Protocol
    The model should not directly manipulate the operating system.
    Instead, it communicates through structured tools.
    Example:
    JSON
    {
    "action_id": "action-42",
    "tool": "repo.apply_patch",
    "arguments": {
    "patch": "**\* Begin Patch\n...",
    **"expected_file_hashes": {
    "**c/parser.py": "sha256:..."
    }
    **}
    }
    Core tools:
    Plain Text
    rep**list_tree
    repo.search
    repo.read
    r**o.apply_patch
    repo.diff

 
shell.ex\*\*

 
test.run

 
git.status
git.diff

 
**sk.finish 11. Repository Understanding
The agent should maintain a lightweight repository map.
Example:
Plain Text
Repository
**├── src/
│ ├── parser.py
│ ├─**compiler.py
│ └── runtime.py
│
**─ tests/
│ ├── test_parser.py
│** └── test_runtime.py
│
├── pyproj**t.toml
└── README.md
The context manager should prioritize:
Issue description
Current plan
Relevant files
Symbol definitions
Failing tests
Recent edits
Build/test output
Repository instructions
Avoid repeatedly sending the entire repository to the model. 12. Training Data
The highest-value training examples are:
Plain Text
Issue

- Repository\*\* +
  Agent Actions
- Tool Results\*\* +
  Patch
- Test Results
- Fin** Outcome
  Example trajectory:
  JSON
  {
  "task_id": "repo_issu**123",

 
"repository": {
"nam**: "example/project",
"commit"**"abc123"
},

 
"issue": "Parser\*\*ails when ...",

 
"trajectory": \*\* {
"step": 1,
"action": {
"tool": "repo.search",
"arguments": {
"query": "parse_header"
}
}
},

 
{
"step": 2,
"action": {
"tool": "repo.read",
"arguments": {
"path": "src/parser.py"
}
}
}
],

 
**verification": {
"tests_passe**: 412,
"tests_failed": 0
},** "reward": 1.0
} 13. Training Data Sources
Potential sources:
Human Software Engineering Data
Plain Text
GitHub Issue
** ↓
Pull Request
↓
Code Chan**s
↓
Review
↓
Tests
``**
Synthetic Tasks
Generate controlled bugs such as:
Plain Text
Inc**rect condition
Missing validation**rong API call
Off-by-one error
Br**en import
Incorrect type
Regressi**
Then require the agent to repair them.
Teacher-Generated Trajectories
A stronger model can generate candidate trajectories.
However:
Plain Text
Teacher Solution
** ↓
Execute
↓
Verify
**
Keep only verified trajectories
**
Never train blindly on teacher-generated reasoning. 14. Data Quality Pipeline
Mermaid diagram
No diagram type detected matching given configuration for text: fl**chart LR RAW["Raw Repository Data"] LICENSE["License / Provenance Check"] DEDUP["Deduplication"] CONTAM["Benchmark Contamination Scan"] EXEC**Execute Task"] VERIFY["Verify Outcome"] QUALITY["Quality Filter"] DATASET["Training Dataset"] RAW --> LICENSE LICE**E --> DEDUP DEDUP --> CONTAM ** CONTAM --> EXEC EXEC --> VE**FY VERIFY --> QUALITY QUA**TY --> DATASET 15. Execution-Based Reward
The strongest reward signal is executable correctness.
Example:
Python
def rew**d(run):

if run.policy_violat\*\*n:
return -1.0

rewar\*\*= 0.0

reward += 0.55 _ run.h**den_test_fraction
reward += 0**0 _ run.regression_test_fraction
** reward += 0.08 \* float(run.bui**\_passed)

reward += 0.05 \* fl**t(
run.lint_and_types_pas**d
)

reward += 0.05 \* run\*\*atch_scope_score

reward += 0\*_4 _ run.reproduction_quality

**eward += 0.03 \* run.tool_protocol**core

reward -= 0.08 \* run.te\*\*\_deletion_fraction

reward -=**.05 \* run.unnecessary_diff_ratio
** reward -= 0.03 \* run.normalize\*\*tool_cost

reward -= 0.03 \* r\*\*.normalized_token_cost

rewar**-= 0.10 \* run.invalid_action_frac**on

return max(-1.0, min(1.0,**eward)) 16. Reward-Hacking Protection
The agent must not be able to obtain reward by:
Plain Text
Deleting tests
Disabling asser**ons
Skipping tests
Changing test **nfiguration
Hard-coding expected **tputs
Modifying evaluation harnes**Suppressing failures
Editing hidd** tests
Verification should therefore run in a fresh sandbox.
Mermaid diagram
Parse error on line 15: ...CLEAN --> TESTS ** TESTS --> RESULT ----------------------^ Expecting 'SEMI', 'NEWLINE', 'EOF', 'AMP', 'START_LINK', 'LINK', 'LINK_ID', got 'NODE_STRING' 17. Secure Sandbox
Every task should execute inside an isolated environment.
Plain Text
Host
│
└── Sandbo** │
├── Read-only repositor**base
│
├── Writable workt**e
│
├── Compiler
│
**├── Test runner
│
├── Dep**dency cache
│
└── Restric\*\*d terminal
Default security policy:
YAML
sandbox:

 
networ\*\*
default: deny

 
filesystem:** repository: read-write
hos** deny

 
secrets:
available: \*\*lse

 
limits:
cpu: 4
mem**y: 16GB
disk: 20GB
proces**s: 256

 
blocked:

- sudo
  \*\* ssh
- host_mount
- docke\*\*socket
- cloud_metadata

18. Human Approval Boundary
    The agent can autonomously:
    Plain Text
    Search repository
    Read files
    Mod**y worktree
    Compile
    Run tests
    Run **nt
    Run type checks
    Generate patch**
    Human approval should be required for:
    Plain Text
    Create external PR
    Push repository
    Deploy applicati**
    Access production
    Access credent**ls
    Publish package
    Modify infrast**cture
    Execute external API action\*\*
19. Evaluation
    Primary benchmark:
    Plain Text
    SWE-bench
    Possible evaluation portfolio:
    Plain Text
    SWE-bench Verified
    SWE-bench**ite
    SWE-bench Multilingual
    Fresh **pository issues
    Internal reposito** benchmark
    Tool-use benchmark
    Sec**ity benchmark
    Long-context benchm\*\*k
    Metrics:
    Plain Text
    Resolved Task Rate

 
Pass@1
Pass@K

 
Regressi\*\* Rate

 
Invalid Tool Call Rate

 
To\*\* Calls / Successful Task

 
Tokens / Successful Task

 
GPU Seconds / Successful Task

 
Cost / Successful Task

 
Median Resolution Steps

 
P95 Resolution Latency

 
Unsafe Action Attempts 20. Model Abstraction
The runtime should never depend directly on a specific model.
Define:
Python
class ModelProvider:

 
def generate(
self,
messages,
tools,
config
):
raise NotImplementedError
Implement adapters:
Plain Text
ModelProvider
│
├── GemmaProvider
├── QwenProvider
├── LlamaProvider
├── MistralProvider
├── DeepSeekProvider
├── OpenAIProvider
└── CustomProvider
This allows the same:
Plain Text
Agent Runtime
Tool Protocol
Sandbox
Verifier
Evaluation
Training Data
to work across models. 21. Training Stack
Recommended stack:
Layer Technology
Training PyTorch
Model framework Hugging Face Transformers
SFT / DPO / GRPO TRL
Parameter-efficient training PEFT
Distributed training FSDP / DeepSpeed
Rollouts Ray
Serving vLLM / SGLang
Sandbox Kubernetes + gVisor
Stronger isolation Firecracker / Kata
Experiment tracking MLflow / W&B
Dataset storage Parquet
Dataset versioning DVC / lakeFS
Observability OpenTelemetry
Metrics Prometheus / Grafana 22. Recommended Repository Structure
Plain Text
iterexa/
│
├── README.md
│
├── pyproject.toml
│
├── configs/
│
├── agent/
│ ├── loop.py
│ ├── state.py
│ ├── planner.py
│ ├── context.py
│ └── memory.py
│
├── models/
│ ├── base.py
│ ├── gemma.py
│ ├── qwen.py
│ ├── llama.py
│ └── registry.py
│
├── tools/
│ ├── schema.py
│ ├── repo.py
│ ├── shell.py
│ ├── tests.py
│ └── policy.py
│
├── sandbox/
│ ├── manager.py
│ ├── images/
│ ├── seccomp/
│ └── network/
│
├── verifier/
│ ├── public_tests.py
│ ├── hidden_tests.py
│ ├── regression.py
│ ├── static_analysis.py
│ └── security.py
│
├── data/
│ ├── ingest/
│ ├── schemas/
│ ├── dedup/
│ ├── provenance/
│ └── contamination/
│
├── training/
│ ├── sft.py
│ ├── dpo.py
│ ├── grpo.py
│ ├── rewards.py
│ └── configs/
│
├── evaluation/
│ ├── swebench/
│ ├── internal/
│ ├── security/
│ └── reports/
│
├── serving/
│ ├── gateway.py
│ ├── adapters/
│ └── templates/
│
├── observability/
│ ├── tracing.py
│ ├── metrics.py
│ └── audit.py
│
├── deploy/
│ ├── docker/
│ ├── helm/
│ └── terraform/
│
└── tests/
├── unit/
├── integration/
├── e2e/
└── adversarial/ 23. Implementation Roadmap
Mermaid diagram 24. Phase 1 — MVP
Build:
Plain Text
Issue Intake
Repository Checkout
Repository Search
File Read
Patch Tool
Terminal
Test Runner
Agent Loop
Verifier
Do not train anything initially.
First establish the prompt-only baseline.
Exit criteria:
Plain Text
Agent can:

 
✓ understand issue
✓ inspect repository
✓ modify code
✓ execute tests
✓ react to failures
✓ produce patch 25. Phase 2 — Data Foundation
Build:
Plain Text
Trajectory Recorder
Dataset Schema
Repository Provenance
License Tracking
Deduplication
Benchmark Contamination Detection
Every training example must be traceable. 26. Phase 3 — Tool-Use SFT
Train:
Plain Text
Search
Read
Patch
Shell
Test
Git
Goal:
Plain Text
≥99% valid tool-call schema
before attempting long-horizon training. 27. Phase 4 — Repository SFT
Train complete trajectories:
Plain Text
Issue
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
Debug
↓
Patch
↓
Test
↓
Success 28. Phase 5 — Preference Optimization
Teach the model to prefer:
Plain Text
Minimal patches
Correct files
Relevant tests
Shorter trajectories
Safer commands
Better plans
Lower token usage
Lower tool usage
Possible methods:
Plain Text
DPO
ORPO
Preference Ranking 29. Phase 6 — Execution-Based RL
The environment becomes the reward source.
Mermaid diagram
Possible methods:
Plain Text
GRPO
PPO
Outcome-Based Optimization 30. Phase 7 — Hardening
Test against:
Plain Text
Malicious repositories
Prompt injection
Destructive commands
Dependency attacks
Secret extraction
Infinite loops
Test manipulation
Benchmark contamination
Context overflow
Hallucinated APIs 31. Phase 8 — Production
Production architecture:
Plain Text
User / Issue Tracker
│
▼
Agent API
│
▼
Orchestrator
│
├──────── Model Gateway
│
├──────── Context Manager
│
└──────── Policy Engine
│
▼
Sandbox
│
▼
Verifier
│
┌──────┴──────┐
│ │
FAIL PASS
│ │
▼ ▼
Iterate Patch Bundle 32. Observability
Every task should generate a trace:
Plain Text
Task
│
├── Model Calls
│
├── Tool Calls
│
├── Files Read
│
├── Files Modified
│
├── Commands Executed
│
├── Test Runs
│
├── Failures
│
├── Rewards
│
└── Final Patch
Recommended:
Plain Text
OpenTelemetry
Prometheus
Grafana
MLflow
Langfuse / Phoenix 33. Model Registry
Each trained model should record:
YAML
model:

 
base_model:
name: qwen-example
revision: abc123

 
training:
method: sft
dataset: swe-trajectories-v3

 
adapter:
type: lora

 
evaluation:
swebench_verified: null
regression_rate: null
unsafe_action_rate: null

 
provenance:
dataset_manifest: datasets/v3/manifest.json

 
security:
sandbox_required: true 34. Key Design Decisions
Model Agnostic
Never couple the agent runtime to Gemma.
Plain Text
Agent
↓
ModelProvider Interface
↓
Any Model
Verifier-Gated
Never trust:
Plain Text
"I fixed the issue."
Trust:
Plain Text
Build Passed
Tests Passed
Regression Passed
Patch Validated
Execution-Grounded Training
The most valuable training signal is:
Plain Text
Action
↓
Real Environment
↓
Observable Result
↓
Verified Reward
Single Agent First
Start with:
Plain Text
Planner + Executor
inside one state machine.
Avoid initially:
Plain Text
Planner Agent
Coder Agent
Reviewer Agent
Tester Agent
Manager Agent
Multi-agent orchestration can be introduced later if evaluation demonstrates a measurable advantage. 35. Long-Term Platform Vision
Mermaid diagram
The long-term goal is therefore larger than a coding model.
It becomes:
A platform for transforming foundation models into execution-grounded autonomous agents. 36. Initial Build Priority
P0
Plain Text
[ ] ModelProvider abstraction
[ ] Agent state machine
[ ] Repository sandbox
[ ] repo.search
[ ] repo.read
[ ] repo.apply_patch
[ ] shell.exec
[ ] test.run
[ ] Verification engine
[ ] Trajectory recorder
[ ] Prompt-only baseline
P1
Plain Text
[ ] SWE-bench harness
[ ] Context manager
[ ] Repository map
[ ] Tool-use dataset
[ ] SFT pipeline
[ ] LoRA / QLoRA
[ ] vLLM serving
[ ] Experiment tracking
P2
Plain Text
[ ] Repository trajectory SFT
[ ] Preference dataset
[ ] DPO / ORPO
[ ] Hidden-test infrastructure
[ ] Reward engine
P3
Plain Text
[ ] Rollout workers
[ ] GRPO / execution RL
[ ] Distributed sandbox execution
[ ] Learned trajectory ranking
[ ] Curriculum learning
P4
Plain Text
[ ] Multi-model benchmarking
[ ] Multi-agent experiments
[ ] Enterprise repository evaluation
[ ] Production approval workflows
[ ] Model promotion pipeline 37. North-Star Metric
The primary metric should not be:
Plain Text
Code generation accuracy
or:
Plain Text
Tokens per second
The north-star metric should be:
Verified software-engineering tasks resolved per unit of compute/cost.
Conceptually:
Plain Text
Verified Tasks Resolved
Agent Efficiency = ─────────────────────────
Compute + Tokens + Time 38. Final Architecture Principle
Plain Text
Foundation Model
│
▼
Post-Training
│
▼
Tool-Using Agent
│
▼
Real Repository
│
▼
Execute
│
▼
Observe
│
▼
Debug
│
▼
Verify
│
▼
Learn
│
└───────────────┐
│
▼
Better Agent
The goal is not to teach a model how to write code.
The goal is to teach a model how to behave like a software engineer. 39. Project Definition
Iterexa is a model-agnostic, execution-grounded post-training framework for transforming foundation models into autonomous software-engineering agents capable of understanding repositories, planning changes, using development tools, modifying code, executing tests, debugging failures, and producing verified software patches.
Its core philosophy is:
Iterate. Execute. Verify. Improve.

 

## VS Code architecture rendering

 
The important change from the Word document is that the architecture is now **native Markdown + Mermaid**, rather than a static embedded diagram.

 
In VS Code, open:

 

```text
architecture.md
 
and use:
Plain Text
Ctrl + Shift + V
 
for Markdown Preview.
The repository can then keep the documentation alongside the implementation:
Plain Text
iterexa/
├── README.md
├── docs/
│ ├── architecture.md
│ ├── training.md
│ ├── agent-runtime.md
│ ├── sandbox.md
│ ├── evaluation.md
│ └── diagrams/
├── agent/
├── models/
├── tools/
├── sandbox/
├── verifier/
├── training/
└── evaluation/
This is actually better than the Word version for the project because the architecture diagrams can evolve through Git alongside the code
