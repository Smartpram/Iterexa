import json
import base64

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from iterexa.agent.runtime import resume_task, run_task, run_task_in_sandbox, run_task_with_model_provider
from iterexa.models.base import ModelProvider
from iterexa.observability.audit import JsonlAuditLogger
from iterexa.observability.schema import AUDIT_SCHEMA_VERSION
from iterexa.security import create_human_approval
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
        return {"status": "ok", "exit_code": 0, "untracked_status": "clean", "unified_diff": "diff --git a/src/parser.py b/src/parser.py\n"}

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


def test_result_bundle_preserves_approval_evidence_without_signature(tmp_path, monkeypatch):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "parser.py").write_text("x = 1\n", encoding="utf-8")
    action = {"tool": "repo.apply_patch", "arguments": {"path": "src/parser.py", "old_text": "x = 1", "new_text": "x = 2"}}
    private_key = Ed25519PrivateKey.generate()
    public_bytes = private_key.public_key().public_bytes_raw()
    monkeypatch.setenv(
        "ITEREXA_APPROVAL_PUBLIC_KEYS",
        json.dumps({"security-reviewer": base64.b64encode(public_bytes).decode("ascii")}),
    )
    payload = {
        "task_id": "task-runtime-approval",
        "issue_text": "Change parser",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "require_human_approval_actions": ["repo.apply_patch"],
        "human_approval": create_human_approval(
            action,
            task_id="task-runtime-approval",
            reviewer="security-reviewer",
            private_key=private_key,
        ),
        "max_steps": 2,
    }
    actions = iter([action, {"tool": "task.finish", "arguments": {}}])

    result = run_task(
        task_payload=payload,
        model_generate=lambda _: next(actions),
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
    )

    decisions = result["bundle"]["approval_decisions"]
    assert result["status"] == "accepted"
    assert decisions[0]["status"] == "granted"
    assert decisions[0]["reviewer"] == "security-reviewer"
    assert "action_fingerprint" in decisions[0]
    assert "signature" not in str(result["bundle"])
    assert "human_approval_secret" not in result["task"]
    assert "signature" not in result["task"]["human_approval"]
    assert result["task"]["human_approval"]["algorithm"] == "Ed25519"


def test_resume_task_replays_only_persisted_pending_action(tmp_path, monkeypatch):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "parser.py").write_text("x = 1\n", encoding="utf-8")
    action = {
        "tool": "repo.apply_patch",
        "arguments": {"path": "src/parser.py", "old_text": "x = 1\n", "new_text": "x = 2\n"},
    }
    payload = {
        "task_id": "task-runtime-resume",
        "issue_text": "Change parser",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "require_human_approval_actions": ["repo.apply_patch"],
        "human_approval": {"signature": "old-signature", "secret": "old-secret"},
        "max_steps": 3,
    }

    paused = run_task(
        task_payload=payload,
        model_generate=lambda _: action,
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
    )
    assert paused["status"] == "paused_for_approval"
    trajectory = json.loads((tmp_path / "traces" / "task-runtime-resume.json").read_text(encoding="utf-8"))
    snapshot = trajectory["task_config"]
    assert snapshot["allowed_paths"] == ["**"]
    assert snapshot["require_human_approval_actions"] == ["repo.apply_patch"]
    assert "human_approval" not in snapshot
    assert "old-signature" not in json.dumps(trajectory)
    assert "old-secret" not in json.dumps(trajectory)

    private_key = Ed25519PrivateKey.generate()
    monkeypatch.setenv(
        "ITEREXA_APPROVAL_PUBLIC_KEYS",
        json.dumps({"security-reviewer": base64.b64encode(private_key.public_key().public_bytes_raw()).decode("ascii")}),
    )
    payload["human_approval"] = create_human_approval(
        action,
        task_id=payload["task_id"],
        reviewer="security-reviewer",
        private_key=private_key,
    )
    # Explicit defaults and omitted defaults normalize to the same configuration.
    payload["allowed_paths"] = ["**"]
    payload["acceptance_commands"] = []

    resumed = resume_task(
        task_payload=payload,
        model_generate=lambda _: {"tool": "task.finish", "arguments": {}},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
    )

    assert resumed["status"] == "accepted"
    assert (tmp_path / "src" / "parser.py").read_text(encoding="utf-8") == "x = 2\n"


def test_resume_executes_snapshot_not_later_caller_mutation(tmp_path, monkeypatch):
    payload = {
        "task_id": "task-resume-snapshot",
        "issue_text": "Inspect parser",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "require_human_approval_actions": ["repo.read"],
        "max_steps": 2,
    }
    action = {"tool": "repo.read", "arguments": {"path": "src/parser.py"}}
    kwargs = {
        "verify": lambda: VerificationReport(accepted=True, patch_valid=True),
        "repository_root": str(tmp_path),
        "trajectory_root": str(tmp_path / "traces"),
    }
    assert run_task(task_payload=payload, model_generate=lambda _: action, **kwargs)["status"] == "paused_for_approval"

    def run_after_caller_mutation(*, task_payload, **run_kwargs):
        payload["issue_text"] = "Changed after validation"
        payload["require_human_approval_actions"].clear()
        return run_task(task_payload=task_payload, **run_kwargs)

    monkeypatch.setattr("iterexa.agent.runtime.run_task", run_after_caller_mutation)
    result = resume_task(task_payload=payload, model_generate=lambda _: pytest.fail("model must not run"), **kwargs)

    assert result["status"] == "paused_for_approval"
    assert result["task"]["issue_text"] == "Inspect parser"
    assert result["task"]["require_human_approval_actions"] == ["repo.read"]
    snapshot = json.loads((tmp_path / "traces" / "task-resume-snapshot.json").read_text(encoding="utf-8"))["task_config"]
    assert snapshot["require_human_approval_actions"] == ["repo.read"]


@pytest.mark.parametrize(
    ("field", "changed"),
    [
        ("require_human_approval_actions", []),
        ("allowed_paths", ["src/**"]),
        ("forbidden_paths", ["secrets/**"]),
        ("acceptance_commands", ["pytest -q"]),
        ("repository_url", "https://github.com/example/other.git"),
        ("base_commit", "def456"),
        ("max_steps", 10),
        ("issue_text", "Different task"),
    ],
)
def test_resume_rejects_changed_task_config_without_executing(tmp_path, monkeypatch, field, changed):
    source = tmp_path / "src" / "parser.py"
    source.parent.mkdir()
    source.write_text("x = 1\n", encoding="utf-8")
    action = {
        "tool": "repo.apply_patch",
        "arguments": {"path": "src/parser.py", "old_text": "x = 1\n", "new_text": "x = 2\n"},
    }
    payload = {
        "task_id": "task-resume-mismatch",
        "issue_text": "Change parser",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "require_human_approval_actions": ["repo.apply_patch"],
        "max_steps": 3,
    }
    kwargs = {
        "verify": lambda: pytest.fail("verification must not run"),
        "repository_root": str(tmp_path),
        "trajectory_root": str(tmp_path / "traces"),
    }
    assert run_task(task_payload=payload, model_generate=lambda _: action, **kwargs)["status"] == "paused_for_approval"
    trajectory_path = tmp_path / "traces" / "task-resume-mismatch.json"
    before = trajectory_path.read_text(encoding="utf-8")
    monkeypatch.setattr("iterexa.agent.runtime.ToolDispatcher", lambda *_: pytest.fail("dispatcher must not be created"))
    changed_payload = {**payload, field: changed, "human_approval": {"signature": "new"}}

    with pytest.raises(ValueError, match="task config"):
        resume_task(task_payload=changed_payload, model_generate=lambda _: pytest.fail("model must not run"), **kwargs)

    assert source.read_text(encoding="utf-8") == "x = 1\n"
    assert trajectory_path.read_text(encoding="utf-8") == before


@pytest.mark.parametrize("corruption", ["missing", "null", "empty", "missing_field", "wrong_type", "matching_wrong_type", "approval", "wrong_task"])
def test_resume_rejects_missing_or_malformed_task_config(tmp_path, monkeypatch, corruption):
    action = {"tool": "repo.apply_patch", "arguments": {"path": "src/a.py", "old_text": "a", "new_text": "b"}}
    payload = {
        "task_id": "task-resume-context",
        "issue_text": "Change parser",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "require_human_approval_actions": ["repo.apply_patch"],
        "max_steps": 3,
    }
    kwargs = {
        "verify": lambda: pytest.fail("verification must not run"),
        "repository_root": str(tmp_path),
        "trajectory_root": str(tmp_path / "traces"),
    }
    assert run_task(task_payload=payload, model_generate=lambda _: action, **kwargs)["status"] == "paused_for_approval"
    path = tmp_path / "traces" / "task-resume-context.json"
    trajectory = json.loads(path.read_text(encoding="utf-8"))
    if corruption == "missing":
        del trajectory["task_config"]
    elif corruption == "null":
        trajectory["task_config"] = None
    elif corruption == "empty":
        trajectory["task_config"] = {}
    elif corruption == "missing_field":
        del trajectory["task_config"]["max_steps"]
    elif corruption in {"wrong_type", "matching_wrong_type"}:
        trajectory["task_config"]["allowed_paths"] = "**"
        if corruption == "matching_wrong_type":
            payload["allowed_paths"] = "**"
    elif corruption == "approval":
        trajectory["task_config"]["human_approval"] = {}
    else:
        trajectory["task_config"]["task_id"] = "different-task"
    path.write_text(json.dumps(trajectory), encoding="utf-8")
    before = path.read_text(encoding="utf-8")
    monkeypatch.setattr("iterexa.agent.runtime.ToolDispatcher", lambda *_: pytest.fail("dispatcher must not be created"))

    with pytest.raises(ValueError, match="task config"):
        resume_task(task_payload=payload, model_generate=lambda _: pytest.fail("model must not run"), **kwargs)

    assert path.read_text(encoding="utf-8") == before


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
