# Security Policy

## Reporting a vulnerability

Please do not open a public issue for a suspected vulnerability. Report it privately to the repository maintainers and include:

- affected component and version or commit;
- reproduction steps or a minimal example;
- observed impact and relevant logs;
- suggested remediation, if available.

## Supported scope

The MVP security scope includes the agent runtime, structured tool policy, repository tools, local and Docker sandbox providers, verification reports, audit outputs, model manifests, and CI governance configuration.

## Response process

1. Acknowledge the report and record a private tracking identifier.
2. Assess reproducibility, privilege boundaries, impact, and exploitability.
3. Create a deterministic regression test and restrict further disclosure while triage is active.
4. Develop and test a fix, including relevant adversarial and full-suite validation.
5. Publish a remediation and affected-version guidance after the fix is available.
6. Credit the reporter unless they request anonymity.

## Repository triage record

Use `iterexa.security_triage.SecurityTriageLedger` to maintain a private, file-backed finding record. Each record must include a safe finding ID, rule ID, severity, title, regression-test reference, and remediation reference as the finding moves through `open`, `triaged`, `remediated`, and `disclosed` states. Do not store credentials, private keys, raw patches, or sensitive reporter data in the ledger. External identity verification, disclosure coordination, and publication remain maintainer operations.

## Release handling

Security fixes should not be accepted solely because functional tests pass. A patch must pass the independent security gate, required CI checks, adversarial tests, dependency audit, and applicable sandbox integration before merge or release.
