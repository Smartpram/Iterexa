import json

import pytest

from iterexa.agent.runtime import run_task, run_task_in_sandbox, run_task_with_model_provider
from iterexa.models.base import ModelProvider
from iterexa.observability.audit import JsonlAuditLogger
from iterexa.observability.schema import AUDIT_SCHEMA_VERSION
from iterexa.verifier.report import VerificationReport


class FakeSandbox:
    def __init__(self) -> None:
        self.created = []
        self.destroyed = []
        self.events = []

    def create(self, task: dict) -> str:
        sandbox_id = "sandbox-1"
        self.created.append((sandbox_id, task))
        return sandbox_id

    def execute(self, sandbox_id: str, action: dict) -> dict:
        self.events.append((sandbox_id, action))
        if action["tool"] == "repo.read":
            return {"status": "ok", "lines": ["x = 1"]}
        if action["tool"] == "shell.exec":
            return {"status": "ok", "exit_code": 0, "stdout": "ok", "stderr": ""}
        return {"status": "ok"}

    def snapshot(self, sandbox_id: str) -> dict:
        return {"unified_diff": "diff --git a/src/parser.py b/src/parser.py\n"}

    def destroy(self, sandbox_id: str) -> None:
        self.destroyed.append(sandbox_id)


class FakeModelProvider(ModelProvider):
    def __init__(self, action: dict):
        self.action = action
        self.seen_tools = None

    def next_action(self, messages, tools):
        self.seen_tools = list(tools)
        return self.action


def test_run_task_records_trajectory_and_returns_result(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "parser.py").write_text("x = 1\n", encoding="utf-8")

    payload = {
        "task_id": "task-runtime-1",
        "issue_text": "Inspect parser",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "max_steps": 4,
    }

    call_count = {"value": 0}

    def model_generate(messages: list[dict]) -> dict:
        call_count["value"] += 1
        if call_count["value"] == 1:
            return {
                "tool": "repo.read",
                "arguments": {"path": "src/parser.py", "start_line": 1, "line_count": 1},
            }
        return {"tool": "task.finish", "arguments": {}}

    result = run_task(
        task_payload=payload,
        model_generate=model_generate,
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
    )

    assert result["status"] == "accepted"
    assert result["trajectory_path"]
    assert "bundle" in result
    assert result["bundle"]["status"] == "accepted"
    assert "verification" in result["bundle"]
    assert "patch" in result["bundle"]
    assert "metrics" in result["bundle"]
    assert result["bundle"]["metrics"]["tool_calls"] >= 1

    trajectory = json.loads((tmp_path / "traces" / "task-runtime-1.json").read_text(encoding="utf-8"))
    assert trajectory["status"] == "accepted"
    assert trajectory["events"]


def test_run_task_rejects_invalid_payload(tmp_path):
    with pytest.raises(ValueError):
        run_task(
            task_payload={"task_id": "missing-fields"},
            model_generate=lambda messages: {"tool": "task.finish", "arguments": {}},
            verify=lambda: VerificationReport(accepted=True),
            repository_root=str(tmp_path),
        )


def test_run_task_in_sandbox_records_trajectory_and_cleans_up(tmp_path):
    payload = {
        "task_id": "task-runtime-sandbox",
        "issue_text": "Inspect parser",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "acceptance_commands": ["pytest -q"],
        "acceptance_command_timeout_seconds": 17,
        "max_steps": 3,
    }

    sandbox = FakeSandbox()
    calls = {"value": 0}

    def model_generate(messages: list[dict]) -> dict:
        calls["value"] += 1
        if calls["value"] == 1:
            return {"tool": "repo.read", "arguments": {"path": "src/parser.py"}}
        return {"tool": "task.finish", "arguments": {}}

    result = run_task_in_sandbox(
        task_payload=payload,
        model_generate=model_generate,
        sandbox=sandbox,
        trajectory_root=str(tmp_path / "traces"),
    )

    assert result["status"] == "accepted"
    assert result["sandbox_id"] == "sandbox-1"
    assert sandbox.destroyed == ["sandbox-1"]
    assert result["bundle"]["verification"]["accepted"] is True
    assert result["bundle"]["verification"]["acceptance_attempts_total"] >= 1
    assert result["bundle"]["verification"]["acceptance_backoff_seconds_total"] == 0
    assert result["bundle"]["patch"]["files_changed_estimate"] == 1
    assert result["bundle"]["metrics"]["steps"] >= 1
    shell_calls = [action for _, action in sandbox.events if action["tool"] == "shell.exec"]
    assert shell_calls
    assert shell_calls[0]["arguments"]["timeout"] == 17
    trajectory = json.loads((tmp_path / "traces" / "task-runtime-sandbox.json").read_text(encoding="utf-8"))
    assert trajectory["status"] == "accepted"


def test_run_task_with_model_provider_uses_tool_schema(tmp_path):
    payload = {
        "task_id": "task-runtime-provider",
        "issue_text": "Inspect parser",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "max_steps": 2,
    }
    provider = FakeModelProvider({"tool": "task.finish", "arguments": {}})

    result = run_task_with_model_provider(
        task_payload=payload,
        model_provider=provider,
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
    )

    assert result["status"] == "accepted"
    assert provider.seen_tools


def test_run_task_emits_events_to_callback(tmp_path):
    payload = {
        "task_id": "task-runtime-events",
        "issue_text": "Inspect parser",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "max_steps": 2,
    }
    events = []

    result = run_task(
        task_payload=payload,
        model_generate=lambda messages: {"tool": "task.finish", "arguments": {}},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
        emit_event=events.append,
    )

    assert result["status"] == "accepted"
    assert any(event["type"] == "task_started" for event in events)
    assert any(event["type"] == "task_finished" for event in events)


def test_jsonl_audit_logger_persists_events(tmp_path):
    logger = JsonlAuditLogger(str(tmp_path / "audit" / "events.jsonl"))
    logger.emit({"type": "task_started", "task_id": "task-1"})
    logger.emit({"type": "task_finished", "task_id": "task-1", "status": "accepted"})

    lines = (tmp_path / "audit" / "events.jsonl").read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    first = json.loads(lines[0])
    second = json.loads(lines[1])
    assert first["type"] == "task_started"
    assert first["audit_schema_version"] == 1
    assert second["audit_schema_version"] == 1


def test_audit_logger_schema_version_matches_shared_constant():
    assert JsonlAuditLogger.AUDIT_SCHEMA_VERSION == AUDIT_SCHEMA_VERSION
