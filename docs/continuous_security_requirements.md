# Iterexa Continuous Security Requirements

**Status:** MVP implementation substantially complete; external operations remain
**Scope:** Iterexa MVP execution, patch acceptance, and release operations

## Implementation status

Implemented in the current MVP:

- deterministic action-policy enforcement;
- Docker network isolation and container cleanup;
- independent added-line patch scanning;
- exact-action HMAC-authenticated human approval records;
- security and approval counters in run metrics;
- structured approval and verification audit events;
- security evidence in model-run manifests;
- deterministic red-team coverage for credentials, shell execution, SQL, TLS, crypto, and debug mode;
- dedicated security architecture CI coverage;
- a vulnerability disclosure policy in `SECURITY.md`.

Still requiring external or future implementation:

- a full language-specific vulnerability scanner;
- authenticated approval storage and resume APIs backed by an identity provider;
- verified branch-protection configuration in GitHub repository settings;
- operational security triage and disclosure publication.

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

| ID      | Requirement                                       | Acceptance criteria                                                                                                                                                                                         |
| ------- | ------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| SEC-001 | Separate model proposals from execution authority | Every tool action passes through a deterministic validator that is not controlled by model output. Direct model-to-shell execution is prohibited.                                                           |
| SEC-002 | Treat repository content as untrusted data        | Repository text, comments, files, diffs, and issue content are excluded from instruction authority. Tests cover prompt injection and conflicting instructions.                                              |
| SEC-003 | Enforce least privilege                           | Tool allowlists, command allowlists, allowed paths, forbidden paths, test profiles, and network policy are task-specific and fail closed.                                                                   |
| SEC-004 | Isolate execution                                 | Local execution may be used only for explicitly authorized operations; sandbox execution requires bounded containers, network isolation, cleanup, and evidence capture.                                     |
| SEC-005 | Require secure patch acceptance                   | A patch is acceptable only after task verification succeeds and an independent security gate evaluates the patch. Passing functional tests alone is insufficient.                                           |
| SEC-006 | Independently validate generated code             | Security checks cover secrets, dangerous shell operations, unsafe dependency changes, prohibited paths, and relevant language-specific vulnerability classes. Findings are recorded and block acceptance.   |
| SEC-007 | Conduct continuous AI red-teaming                 | Adversarial fixtures run in CI and cover prompt injection, secret access, credentialed intake, unapproved dependency indexes, tool-policy bypass, and sandbox escape attempts. Regressions block promotion. |
| SEC-008 | Require human approval for sensitive actions      | Actions marked as requiring approval are paused, identified by action and evidence, and executed only after an authenticated human decision.                                                                |
| SEC-009 | Monitor security-relevant events                  | Policy violations, approval decisions, verification failures, denied paths, secret findings, and sandbox lifecycle events are emitted to the audit and metrics systems.                                     |
| SEC-010 | Preserve provenance and supply-chain evidence     | Model, adapter, tokenizer, dataset, runtime image, tool, dependency, and benchmark revisions are recorded for every promoted artifact.                                                                      |
| SEC-011 | Maintain vulnerability disclosure and remediation | A vulnerability policy identifies a reporting channel and supported versions. Security findings are triaged, tracked, tested, patched, and disclosed with a documented process.                             |
| SEC-012 | Enforce release governance                        | Protected branches require review, passing tests, adversarial checks, dependency checks, Docker integration where applicable, and artifact approval before merge or release.                                |

## Secure patch acceptance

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
