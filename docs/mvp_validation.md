# MVP Validation Runbook

## Build sandbox image

```powershell
docker build -t iterexa-dev-sandbox:latest -f iterexa/sandbox/images/Dockerfile .
```

## Local acceptance run

```powershell
.\.venv\Scripts\python.exe -m iterexa `
  --task tasks/sample_task.json `
  --repo . `
  --trajectory-root .trajectories `
  --audit-log .audit/events.jsonl `
  --write-manifest `
  --manifest-root .model_registry `
  --require-gates-pass
```

To force legacy smoke verification instead of executing `acceptance_commands`, add:

```powershell
--smoke-verify
```

## Docker sandbox run

```powershell
.\.venv\Scripts\python.exe -m iterexa `
  --task tasks/sample_task.json `
  --repo . `
  --mode sandbox `
  --docker-image iterexa-dev-sandbox:latest `
  --audit-log .audit/events.jsonl `
  --write-manifest `
  --manifest-root .model_registry
```

## Test suite

```powershell
.\.venv\Scripts\python.exe -m pytest
```

## Audit log validation

```powershell
.\.venv\Scripts\python.exe -m iterexa --validate-audit-log .audit/events.jsonl
```

Exit codes:

- `0`: audit log valid
- `3`: audit log invalid against descriptor metadata
- `4`: audit validation error (missing file or malformed JSON)

Strict mode during task execution:

```powershell
.\.venv\Scripts\python.exe -m iterexa --task tasks/sample_task.json --repo . --audit-log .audit/events.jsonl --strict-audit
```

- `5`: task run completed but strict audit validation failed

## MVP exit indicators

- No critical policy violations
- 100% verification required for accepted patches
- Trajectory JSON written for every run
- Audit JSONL written when `--audit-log` is set
- Model manifest written when `--write-manifest` is set
- Verification telemetry includes acceptance attempts and cumulative retry backoff seconds
- Verification audit events expose `acceptance_attempts_total` and `acceptance_backoff_seconds_total`
- Every audit event includes `audit_schema_version` for parser compatibility
- Stream includes `audit_schema_descriptor` event declaring schema name and version

## Timeout tuning

- Use `acceptance_command_timeout_seconds` in task JSON to bound each acceptance command.
- Keep it less than or equal to `max_wall_seconds`.
- Use `acceptance_command_retries` to retry flaky acceptance commands before failing verification.
- Use `acceptance_command_retry_backoff_seconds` (0-60) to slow repeated retries with bounded exponential backoff.

## Audit schema changelog

- Version 1
- `audit_schema_version` on every event
- event `type`
- `task_id` when task-scoped
- verification telemetry fields: `acceptance_attempts_total`, `acceptance_backoff_seconds_total`
- descriptor metadata fields: `common_required_fields`, `task_scoped_required_fields`, `verification_telemetry_fields`

## Audit validation utility

- Use `iterexa.observability.validator.validate_event_stream(events)` to validate audit events against the in-stream descriptor metadata.
- The validator returns an empty list when the stream is valid.
