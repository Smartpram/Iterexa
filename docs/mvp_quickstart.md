# Iterexa MVP Quickstart

## Local mode

Run one task with local tool dispatch:

```powershell
.\.venv\Scripts\python.exe -m iterexa --task tasks/sample_task.json --repo . --trajectory-root .trajectories
```

## Sandbox mode

Run one task through Docker sandbox provider:

```powershell
.\.venv\Scripts\python.exe -m iterexa --task tasks/sample_task.json --repo . --mode sandbox --docker-image iterexa-dev-sandbox:latest --trajectory-root .trajectories
```

## Validate audit log

Validate a JSONL audit file against the in-stream descriptor schema:

```powershell
.\.venv\Scripts\python.exe -m iterexa --validate-audit-log .audit/events.jsonl
```

Enforce audit validity during a task run:

```powershell
.\.venv\Scripts\python.exe -m iterexa --task tasks/sample_task.json --repo . --audit-log .audit/events.jsonl --strict-audit
```

Notes:
- `--repo` is required for local mode tool execution.
- Sandbox mode ignores `--repo` and runs actions inside the sandbox.
- The command prints JSON with `status` and `trajectory_path`.
- Set `acceptance_command_timeout_seconds` in the task JSON to cap each acceptance command runtime.
- Set `acceptance_command_retries` in the task JSON to retry flaky acceptance command failures.
- Set `acceptance_command_retry_backoff_seconds` to add bounded exponential delay between retries.
