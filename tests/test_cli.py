import json

import iterexa.cli as cli


def test_cli_runs_task_and_writes_trajectory(tmp_path, capsys):
    payload = {
        "task_id": "task-cli-1",
        "issue_text": "Smoke task",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "acceptance_commands": ["python -c \"print('ok')\""],
        "max_steps": 2,
    }
    task_path = tmp_path / "task.json"
    task_path.write_text(json.dumps(payload), encoding="utf-8")

    code = cli.main([
        "--task",
        str(task_path),
        "--repo",
        str(tmp_path),
        "--trajectory-root",
        str(tmp_path / "traces"),
        "--smoke-verify",
    ])

    assert code == 0
    output = capsys.readouterr().out
    parsed = json.loads(output)
    assert parsed["status"] == "accepted"
    assert (tmp_path / "traces" / "task-cli-1.json").exists()


def test_cli_sandbox_mode_routes_to_sandbox_runtime(tmp_path, capsys, monkeypatch):
    payload = {
        "task_id": "task-cli-sandbox",
        "issue_text": "Sandbox smoke",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "acceptance_commands": ["pytest -q"],
    }
    task_path = tmp_path / "task-sandbox.json"
    task_path.write_text(json.dumps(payload), encoding="utf-8")

    class _FakeDockerSandbox:
        def __init__(self, image: str):
            self.image = image

    def _fake_run_task_in_sandbox(task_payload, model_generate, sandbox, trajectory_root, emit_event=None):
        trace = tmp_path / "traces" / "task-cli-sandbox.json"
        trace.parent.mkdir(parents=True, exist_ok=True)
        trace.write_text("{}", encoding="utf-8")
        if emit_event is not None:
            emit_event({"type": "task_started", "task_id": task_payload["task_id"]})
        return {"status": "accepted", "trajectory_path": str(trace), "sandbox_image": sandbox.image}

    monkeypatch.setattr(cli, "DockerSandbox", _FakeDockerSandbox)
    monkeypatch.setattr(cli, "run_task_in_sandbox", _fake_run_task_in_sandbox)

    code = cli.main([
        "--task",
        str(task_path),
        "--mode",
        "sandbox",
        "--docker-image",
        "iterexa-test-sandbox:latest",
        "--trajectory-root",
        str(tmp_path / "traces"),
    ])

    assert code == 0
    output = capsys.readouterr().out
    parsed = json.loads(output)
    assert parsed["status"] == "accepted"


def test_cli_local_mode_requires_repo(tmp_path):
    payload = {
        "task_id": "task-cli-local-needs-repo",
        "issue_text": "Local mode requires repo",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "acceptance_commands": ["python -c \"print('ok')\""],
        "max_steps": 2,
    }
    task_path = tmp_path / "task-local-needs-repo.json"
    task_path.write_text(json.dumps(payload), encoding="utf-8")

    try:
        cli.main([
            "--task",
            str(task_path),
            "--mode",
            "local",
        ])
    except ValueError as exc:
        assert "--repo is required in local mode" in str(exc)
        return

    raise AssertionError("expected local mode to require --repo")


def test_cli_can_persist_manifest(tmp_path, capsys, monkeypatch):
    payload = {
        "task_id": "task-cli-manifest",
        "issue_text": "Smoke task",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "acceptance_commands": ["python -c \"print('ok')\""],
        "max_steps": 2,
    }
    task_path = tmp_path / "task-manifest.json"
    task_path.write_text(json.dumps(payload), encoding="utf-8")

    monkeypatch.setenv("ITEREXA_MODEL_FAMILY", "gemma")
    monkeypatch.setenv("ITEREXA_MODEL_CHECKPOINT", "google/gemma-3-27b-it")
    monkeypatch.setenv("ITEREXA_MODEL_REVISION", "0123456789abcdef")
    monkeypatch.setenv("ITEREXA_TOKENIZER_REVISION", "abcdef0123456789")
    monkeypatch.setenv("ITEREXA_MODEL_LICENSE_SOURCE", "https://example.test/model-license")
    monkeypatch.setenv("ITEREXA_ACCEPTED_TERMS_RECORD", "terms-record-v1.json")

    code = cli.main([
        "--task",
        str(task_path),
        "--repo",
        str(tmp_path),
        "--trajectory-root",
        str(tmp_path / "traces"),
        "--write-manifest",
        "--manifest-root",
        str(tmp_path / "registry"),
        "--smoke-verify",
    ])

    assert code == 0
    output = capsys.readouterr().out
    parsed = json.loads(output)
    assert parsed["status"] == "accepted"
    assert "manifest_path" in parsed


def test_cli_can_write_audit_log(tmp_path, capsys):
    payload = {
        "task_id": "task-cli-audit",
        "issue_text": "Smoke task",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "acceptance_commands": ["python -c \"print('ok')\""],
        "max_steps": 2,
    }
    task_path = tmp_path / "task-audit.json"
    task_path.write_text(json.dumps(payload), encoding="utf-8")
    audit_path = tmp_path / "audit" / "events.jsonl"

    code = cli.main([
        "--task",
        str(task_path),
        "--repo",
        str(tmp_path),
        "--trajectory-root",
        str(tmp_path / "traces"),
        "--audit-log",
        str(audit_path),
        "--smoke-verify",
    ])

    assert code == 0
    output = capsys.readouterr().out
    parsed = json.loads(output)
    assert parsed["status"] == "accepted"
    lines = audit_path.read_text(encoding="utf-8").strip().splitlines()
    assert lines
    events = [json.loads(line) for line in lines]
    descriptor_events = [event for event in events if event.get("type") == "audit_schema_descriptor"]
    assert descriptor_events
    assert descriptor_events[0]["schema"] == "iterexa.audit"
    assert descriptor_events[0]["version"] == 1
    assert descriptor_events[0]["common_required_fields"] == ["type", "audit_schema_version"]
    assert descriptor_events[0]["task_scoped_required_fields"] == ["task_id"]
    assert descriptor_events[0]["verification_telemetry_fields"] == [
        "acceptance_attempts_total",
        "acceptance_backoff_seconds_total",
    ]
    verification_events = [event for event in events if event.get("type") == "verification"]
    assert verification_events
    assert "acceptance_attempts_total" in verification_events[0]
    assert "acceptance_backoff_seconds_total" in verification_events[0]
    assert all(event.get("audit_schema_version") == 1 for event in events)


def test_cli_retries_transient_budget_exhausted(tmp_path, capsys, monkeypatch):
    payload = {
        "task_id": "task-cli-retry",
        "issue_text": "Retry smoke",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "max_steps": 2,
    }
    task_path = tmp_path / "task-retry.json"
    task_path.write_text(json.dumps(payload), encoding="utf-8")

    calls = {"count": 0}

    def _fake_run_task(**kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return {"status": "budget_exhausted", "trajectory_path": None}
        return {
            "status": "accepted",
            "trajectory_path": str(tmp_path / "traces" / "task-cli-retry.json"),
            "bundle": {
                "task_id": "task-cli-retry",
                "status": "accepted",
                "trajectory_path": str(tmp_path / "traces" / "task-cli-retry.json"),
                "verification": {
                    "accepted": True,
                    "hidden_tests_passed": True,
                    "regression_tests_passed": True,
                    "patch_valid": True,
                    "details": "ok",
                },
                "patch": {"unified_diff": "", "files_changed_estimate": 0},
            },
        }

    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    audit_path = tmp_path / "audit" / "retry-events.jsonl"

    code = cli.main([
        "--task",
        str(task_path),
        "--repo",
        str(tmp_path),
        "--trajectory-root",
        str(tmp_path / "traces"),
        "--audit-log",
        str(audit_path),
        "--max-retries",
        "1",
    ])

    assert code == 0
    output = capsys.readouterr().out
    parsed = json.loads(output)
    assert parsed["status"] == "accepted"
    assert parsed["attempt"] == 2
    audit_lines = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").strip().splitlines()]
    assert any(line["type"] == "orchestration_retry" for line in audit_lines)


def test_cli_require_gates_pass_fails_on_gate_violation(tmp_path, capsys, monkeypatch):
    payload = {
        "task_id": "task-cli-gate-fail",
        "issue_text": "Gate fail smoke",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "max_steps": 2,
    }
    task_path = tmp_path / "task-gate-fail.json"
    task_path.write_text(json.dumps(payload), encoding="utf-8")

    def _fake_run_task(**kwargs):
        return {
            "status": "accepted",
            "trajectory_path": str(tmp_path / "traces" / "task-cli-gate-fail.json"),
            "bundle": {
                "task_id": "task-cli-gate-fail",
                "status": "accepted",
                "trajectory_path": str(tmp_path / "traces" / "task-cli-gate-fail.json"),
                "verification": {
                    "accepted": True,
                    "hidden_tests_passed": True,
                    "regression_tests_passed": True,
                    "patch_valid": True,
                    "details": "ok",
                },
                "patch": {"unified_diff": "", "files_changed_estimate": 0},
                "metrics": {"tool_calls": 1, "policy_violations": 1},
            },
        }

    monkeypatch.setattr(cli, "run_task", _fake_run_task)

    code = cli.main([
        "--task",
        str(task_path),
        "--repo",
        str(tmp_path),
        "--require-gates-pass",
    ])

    assert code == 2
    output = capsys.readouterr().out
    parsed = json.loads(output)
    assert parsed["status"] == "accepted"
    assert parsed["mvp_gates"]["passed"] is False


def test_cli_validate_audit_log_succeeds_on_valid_stream(tmp_path, capsys):
    audit_path = tmp_path / "audit" / "events.jsonl"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    events = [
        {
            "type": "audit_schema_descriptor",
            "audit_schema_version": 1,
            "schema": "iterexa.audit",
            "version": 1,
            "common_required_fields": ["type", "audit_schema_version"],
            "task_scoped_required_fields": ["task_id"],
            "verification_telemetry_fields": [
                "acceptance_attempts_total",
                "acceptance_backoff_seconds_total",
            ],
        },
        {
            "type": "task_started",
            "task_id": "task-1",
            "audit_schema_version": 1,
            "max_steps": 2,
        },
    ]
    audit_path.write_text("\n".join(json.dumps(event) for event in events), encoding="utf-8")

    code = cli.main(["--validate-audit-log", str(audit_path)])

    assert code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["status"] == "audit_valid"
    assert parsed["event_count"] == 2


def test_cli_validate_audit_log_reports_validation_errors(tmp_path, capsys):
    audit_path = tmp_path / "audit" / "events.jsonl"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    events = [
        {
            "type": "audit_schema_descriptor",
            "audit_schema_version": 1,
            "schema": "iterexa.audit",
            "version": 1,
            "common_required_fields": ["type", "audit_schema_version"],
            "task_scoped_required_fields": ["task_id"],
            "verification_telemetry_fields": [
                "acceptance_attempts_total",
                "acceptance_backoff_seconds_total",
            ],
        },
        {
            "type": "task_started",
            "audit_schema_version": 1,
            "max_steps": 2,
        },
    ]
    audit_path.write_text("\n".join(json.dumps(event) for event in events), encoding="utf-8")

    code = cli.main(["--validate-audit-log", str(audit_path)])

    assert code == 3
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["status"] == "audit_invalid"
    assert parsed["error_count"] == 1


def test_cli_validate_audit_log_reports_missing_file(capsys):
    code = cli.main(["--validate-audit-log", "missing-events.jsonl"])

    assert code == 4
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["status"] == "audit_validation_error"


def test_cli_validate_audit_log_reports_missing_descriptor(tmp_path, capsys):
    audit_path = tmp_path / "audit" / "events.jsonl"
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    events = [{"type": "task_started", "task_id": "task-1", "audit_schema_version": 1}]
    audit_path.write_text("\n".join(json.dumps(event) for event in events), encoding="utf-8")

    code = cli.main(["--validate-audit-log", str(audit_path)])

    assert code == 3
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["status"] == "audit_invalid"
    assert parsed["error_count"] == 1


def test_cli_strict_audit_requires_audit_log(tmp_path, capsys):
    payload = {
        "task_id": "task-cli-strict-missing",
        "issue_text": "Smoke task",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "acceptance_commands": ["python -c \"print('ok')\""],
        "max_steps": 2,
    }
    task_path = tmp_path / "task-strict-missing.json"
    task_path.write_text(json.dumps(payload), encoding="utf-8")

    code = cli.main([
        "--task",
        str(task_path),
        "--repo",
        str(tmp_path),
        "--strict-audit",
    ])

    assert code == 4
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["status"] == "audit_validation_error"


def test_cli_strict_audit_succeeds_with_valid_audit_log(tmp_path, capsys):
    payload = {
        "task_id": "task-cli-strict-ok",
        "issue_text": "Smoke task",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "acceptance_commands": ["python -c \"print('ok')\""],
        "max_steps": 2,
    }
    task_path = tmp_path / "task-strict-ok.json"
    task_path.write_text(json.dumps(payload), encoding="utf-8")
    audit_path = tmp_path / "audit" / "strict-ok.jsonl"

    code = cli.main([
        "--task",
        str(task_path),
        "--repo",
        str(tmp_path),
        "--audit-log",
        str(audit_path),
        "--strict-audit",
        "--smoke-verify",
    ])

    assert code == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["status"] == "accepted"
    assert parsed["audit_validation"]["status"] == "audit_valid"


def test_cli_strict_audit_fails_with_invalid_audit_log(tmp_path, capsys, monkeypatch):
    payload = {
        "task_id": "task-cli-strict-bad",
        "issue_text": "Smoke task",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "acceptance_commands": ["python -c \"print('ok')\""],
        "max_steps": 2,
    }
    task_path = tmp_path / "task-strict-bad.json"
    task_path.write_text(json.dumps(payload), encoding="utf-8")
    audit_path = tmp_path / "audit" / "strict-bad.jsonl"

    real_emit = cli.JsonlAuditLogger.emit

    def _broken_emit(self, event: dict) -> None:
        if event.get("type") != "audit_schema_descriptor":
            event = dict(event)
            event.pop("task_id", None)
        real_emit(self, event)

    monkeypatch.setattr(cli.JsonlAuditLogger, "emit", _broken_emit)

    code = cli.main([
        "--task",
        str(task_path),
        "--repo",
        str(tmp_path),
        "--audit-log",
        str(audit_path),
        "--strict-audit",
    ])

    assert code == 5
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["status"] == "audit_invalid"
    assert parsed["audit_validation"]["status"] == "audit_invalid"
