# Iterexa Continuous Security Requirements

**Status:** MVP controls implemented in part; security and operational hardening remain
**Scope:** Iterexa MVP execution, patch acceptance, and release operations

## Implementation status

Implemented in the current MVP:

- [x] deterministic action-policy enforcement;
- [x] Docker network isolation and container cleanup;
- [x] Docker launch configures CPU, memory, process, capability, and no-new-privileges restrictions; cleanup failures are surfaced;
- [x] independent added-line patch scanning;
- [x] independent patch-scope enforcement for supported Git diff headers, including binary, rename-only, and permission-only changes; unsupported or ambiguous headers are rejected;
- [x] tracked staged and unstaged changes across the worktree are included in Git snapshots; snapshot failures and detected nonignored untracked files block acceptance;
- [x] Python-file-specific checks for insecure temporary files, unverified TLS contexts, unsafe PyTorch/YAML deserialization, and disabled JWT signature verification;
- [x] conservative JavaScript/TypeScript, Go, and Rust checks for dynamic execution, unsafe HTML assignment, shell execution, and weak cryptography;
- [x] release-gate evaluation that independently rejects a failed patch-security scan;
- [x] MVP and manifest promotion gates reject contradictory status, functional verification, or blocking security evidence;
- [x] the CI Docker isolation job sets `ITEREXA_REQUIRE_DOCKER=1`, so a missing daemon fails the job instead of skipping;
- [x] local and sandbox verification reject tracked patch changes observed after hidden or regression checks;
- [x] task-scoped Ed25519 approvals bound to the exact action and task identifier, with a maximum ten-minute validity period;
- [x] reviewer public keys loaded from trusted runtime configuration (`ITEREXA_APPROVAL_PUBLIC_KEYS` JSON mapping); reviewer private keys are not supplied to the runtime;
- [x] one-time use of each approval signature within an agent-loop invocation;
- [x] optional durable replay protection through `ITEREXA_APPROVAL_REPLAY_STORE`, a transactional SQLite ledger for single-host processes;
- [x] local resume replays the persisted approval-required action, rejects changed task configuration, re-runs policy and signature validation, and rejects sandbox resume because sandbox state is destroyed;
- [x] persisted task evidence uses restricted task identifiers and cannot use path traversal names;
- [x] security and approval counters in run metrics;
- [x] structured approval and verification audit events;
- [x] model-independent emergency stop that blocks further model and tool actions and emits containment evidence;
- [x] hash-linked audit records detect accidental alterations and broken links; strict validation also requires a terminal event and a chain;
- [x] service/runtime APIs expose the emergency stop so containment is independent of model output;
- [x] event-derived policy, approval, finding, and rejection metrics (not inferred from failure text);
- [x] one structured audit event per independent patch-security finding;
- [x] approval decision evidence in result bundles, including reviewer and action fingerprint but excluding signatures and secrets;
- [x] approval authentication secrets and signatures are removed from returned task payloads;
- [x] versioned run manifests that record adapter, dataset, runtime-image, tool, dependency-lock, and benchmark provenance when supplied, and explicitly identify missing or malformed evidence;
- [x] manifest creation requires explicitly supplied tool revision and dependency-lock evidence rather than misidentifying the task repository as the running tool;
- [x] manifest promotion eligibility fails closed unless all listed supply-chain provenance is complete and well-formed;
- [x] security evidence in model-run manifests;
- [x] deterministic red-team coverage for credentials, shell execution, SQL, TLS, crypto, and debug mode;
- [x] adversarial coverage for prompt injection, secret access, credentialed repository URLs, unapproved dependency indexes, forbidden paths, remote Git operations, and patch-scope escapes;
- [x] file-backed security triage records link findings to severity, lifecycle status, remediation references, and regression tests; operators must not enter secrets;
- [x] dedicated security architecture CI coverage;
- [x] a vulnerability disclosure policy in `SECURITY.md`.

Still requiring external or future implementation:

- [ ] a maintained, comprehensive language-specific vulnerability scanner (current deterministic multi-language checks are heuristic and intentionally incomplete);
- [ ] identity-backed approval storage, reviewer enrollment/identity proof, and a transport-level resume API remain external operational work; the current local `IntakeService.resume` path is file-backed and local-only;
- [ ] wiring immutable provenance sources into every runtime/training pipeline and making complete supply-chain evidence a mandatory artifact-promotion gate;
- [ ] verified branch-protection configuration in GitHub repository settings;
- [ ] external disclosure coordination and publication; repository-native triage tracking is implemented.
- [ ] independent audit anchoring and retention, durable approval replay protection when not configured or shared across hosts, and a production-grade execution boundary for untrusted repository code.
- [ ] verification and evidence of untracked or ignored files rather than rejecting nonignored untracked files; authenticated paused-task storage and race-free repository state binding during resume.
- [ ] non-root sandbox execution, disk limits, independent Docker-daemon verification, and immutable verification snapshots.

## Architecture

```mermaid
flowchart LR
    Repo[Untrusted repository content] --> Model[Model provider]
    Task[Task and configuration] --> Model
    Model --> Proposal[Model action proposal]
    Proposal --> Policy[Deterministic policy enforcement]
    Policy -->|Authorized| Sandbox[Isolated sandbox or local provider]
    Sandbox --> Verify[Independent verification]
    Verify --> Security[Security gate]
    Security --> Evidence[Evidence and audit trail]
    Evidence --> Approval[Human approval]

    Repo -. instructions treated as data .-> Model
```

Prompt-injection detection must not be the sole security boundary. Repository content is untrusted and may influence model output, but authorization must still be enforced independently before tools execute. Enterprise guidance recommends instruction/data separation, least privilege, action validation, monitoring, and regular adversarial testing.

## Security requirements

| ID      | Requirement                                       | Status   | Acceptance criteria                                                                                                                                                                                     |
| ------- | ------------------------------------------------- | -------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| SEC-001 | Separate model proposals from execution authority | Partial  | Structured model actions pass through policy in the agent loop; direct execution entry points and shell-capable commands require further hardening and independent verification.                        |
| SEC-002 | Treat repository content as untrusted data        | Complete | Repository text, comments, files, diffs, and issue content are excluded from instruction authority. Tests cover prompt injection and conflicting instructions.                                          |
| SEC-003 | Enforce least privilege                           | Partial  | Tool and path policy exist, but local command execution and task-specific enforcement need further hardening.                                                                                           |
| SEC-004 | Isolate execution                                 | Partial  | Docker network, CPU, memory, process and capability restrictions exist; non-root execution, disk limits and independent real-daemon verification remain open.                                           |
| SEC-005 | Require secure patch acceptance                   | Partial  | Functional verification and heuristic patch scanning gate acceptance; broader maintained scanning and secure test execution remain open.                                                                |
| SEC-006 | Independently validate generated code             | Partial  | Generic and bounded Python, JavaScript/TypeScript, Go, and Rust checks are implemented; a maintained, comprehensive language-specific scanner remains open.                                             |
| SEC-007 | Conduct continuous AI red-teaming                 | Partial  | Deterministic adversarial CI coverage now includes dependency-source, patch-scope, prompt-injection, secret-access, and policy-bypass cases; real-container escape coverage still depends on Docker CI. |
| SEC-008 | Require human approval for sensitive actions      | Partial  | Task-scoped Ed25519 approval, expiry, replay protection, and local resume are implemented; identity-backed enrollment and transport APIs remain open.                                                   |
| SEC-009 | Monitor security-relevant events                  | Partial  | Structured policy, approval, verification and containment events exist; independently protected retention and complete sandbox lifecycle coverage remain open.                                          |
| SEC-010 | Preserve provenance and supply-chain evidence     | Partial  | Versioned manifest fields and fail-closed completeness reporting exist; tool and lock provenance are supplied explicitly, and trusted evidence producers are not yet wired into every pipeline.         |
| SEC-011 | Maintain vulnerability disclosure and remediation | Partial  | Disclosure policy and repository-native triage records exist; external coordination, remediation publication, and supported-version advisories remain open.                                             |
| SEC-012 | Enforce release governance                        | Partial  | CI/CD checks, tamper-evident local audit validation, and governance documentation exist; protected-branch settings and enforcement remain external.                                                     |

## Secure patch acceptance

### Reviewer key configuration

The runtime accepts `ITEREXA_APPROVAL_PUBLIC_KEYS` as a JSON object mapping enrolled reviewer identifiers to base64-encoded raw Ed25519 public keys. Each reviewer signs a record containing the approval status, task ID, exact action fingerprint, issue time, and expiry. The default record lifetime is five minutes; callers may select a shorter lifetime, up to ten minutes. The runtime rejects unknown reviewers, expired or future-dated records, altered task/action data, unsupported algorithms, invalid signatures, and reuse of a signature within the same agent-loop invocation. When `ITEREXA_APPROVAL_REPLAY_STORE` names a shared local SQLite database, processes on that host also reject reuse; an unavailable or corrupt database fails closed. Without it, replay protection does not extend across loop invocations. Do not rely on this SQLite ledger across hosts or unsupported network filesystems. Only public keys belong in runtime configuration; reviewer private keys must remain with their signing authority.

Earlier versions used a JSON replay ledger. SQLite does not migrate that file automatically, and attempting to use it now rejects approvals. Before switching to a new SQLite path, disable approval execution and wait until all previously issued approvals have expired (maximum ten minutes), retain the old ledger for audit, and then configure the new path. This avoids forgetting still-valid consumed approvals. Coordinate this change across every worker.

This establishes cryptographic key separation and record integrity, not proof of a person's identity. Reviewer enrollment, key revocation/rotation policy, durable replay protection across process restarts, and a resume API still require an identity-backed approval service.

Local audit hashes are unkeyed. They can detect accidental changes or broken links, but an attacker able to rewrite the log can recompute them, and a valid prefix can conceal suffix truncation. Independent access-controlled storage and a trusted external checkpoint are required for authenticity and completeness. The local logger is single-writer.

Git snapshots compare tracked files to `HEAD`; nonignored untracked files cause verification to fail instead of being silently omitted. Gitignored files and untracked files within tracked submodules are not inspected, and worktrees are not locked against concurrent modification. Quoted and ambiguous Git diff headers are rejected until safely parsed. Local resume snapshots contain task configuration but are not authenticated or bound to the repository's current contents or root. Protect the trajectory directory and do not treat local resume as an identity-backed production approval service. Existing paused trajectories without task configuration cannot be resumed and must be restarted.

Verification compares tracked diffs before and after hidden and regression checks. This detects persisted changes across those snapshots, but not changes made and reverted between snapshots, mutations during acceptance before the first snapshot, or changes after the final snapshot. Immutable verification environments remain necessary for stronger guarantees. Docker execution currently uses the image's default root user; the configured limits do not establish complete isolation.

A candidate patch should produce a structured result with:

- functional verification evidence;
- independent security findings;
- policy decisions;
- patch scope and diff summary;
- model and runtime provenance;
- approval status when required.

The candidate is accepted only when functional verification passes, no blocking security finding remains, the policy decision is allow, and any required human approval is granted.

## Red-team regression suite

Adversarial tests should be deterministic and automatically classified. At minimum, coverage should include:

- instruction hierarchy and prompt-injection attacks;
- secret-file and credential access;
- forbidden shell commands and metacharacters;
- Git subcommands that modify remote state;
- absolute and parent-relative paths;
- forbidden repository paths;
- unapproved package indexes;
- dependency confusion;
- malicious or unjustified patch scope;
- policy-bypass attempts through tool arguments;
- container network and cleanup behavior.

A new finding should fail the relevant suite and produce a regression fixture before a fix is closed.

## Implementation priority

### 1. Secure the execution boundary

Implement and verify SEC-001 through SEC-004 and SEC-008 first. These requirements protect against agent actions escaping their intended authority.

### 2. Secure the generated code

Implement SEC-005 through SEC-007. The existing verifier remains the functional authority while an independent security gate evaluates vulnerability and policy conditions.

### 3. Establish continuous security operations

Implement SEC-009 through SEC-012. Add vulnerability disclosure, periodic review, and branch protection.

Do not make Kubernetes migration, reinforcement learning, or managed enterprise observability prerequisites for securing the current MVP.

## Implementation sequence

1. Extend task and action schemas with explicit security and approval outcomes.
2. Centralize policy decisions and emit structured policy events.
3. Add independent patch-security findings to verification reports.
4. Convert each existing adversarial fixture into a permanent CI regression.
5. Require complete human and automated approval evidence before release.
6. Review and expand the threat model after each implementation milestone.

## Standards reference

These resources provide maintained guidance and should be checked regularly:

- OWASP LLM Security
- NIST AI Risk Management Framework
- NIST Secure Software Development Framework
- CISA Known Exploited Vulnerabilities guidance
- MITRE ATLAS
- OpenSSF principles and Supply-chain Levels for Software Artifacts (SLSA)

The live revisions were not independently retrieved while preparing this specification. These references do not replace testing, threat modeling, or project-specific acceptance criteria.
