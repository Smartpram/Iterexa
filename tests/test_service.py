import base64
import json

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from iterexa.data.result import ResultBundle
import iterexa.serving.service as service_module
from iterexa.security import create_human_approval
from iterexa.security_containment import EmergencyStop
from iterexa.serving.service import IntakeService
from iterexa.verifier.report import VerificationReport


class FakeSandbox:
    def create(self, task: dict) -> str:
        return "service-sandbox-1"

    def execute(self, sandbox_id: str, action: dict) -> dict:
        if action["tool"] == "shell.exec":
            return {"status": "ok", "exit_code": 0, "stdout": "ok", "stderr": ""}
        return {"status": "ok"}

    def snapshot(self, sandbox_id: str) -> dict:
        return {"status": "ok", "exit_code": 0, "untracked_status": "clean", "unified_diff": "diff --git a/src/a.py b/src/a.py\n"}

    def destroy(self, sandbox_id: str) -> None:
        return None


def test_intake_service_returns_typed_bundle(tmp_path):
    service = IntakeService(
        model_generate=lambda messages: {"tool": "task.finish", "arguments": {}},
        verify=lambda: VerificationReport(
            accepted=True,
            patch_valid=True,
            hidden_tests_passed=True,
            regression_tests_passed=True,
        ),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
        sandbox_factory=lambda: FakeSandbox(),
    )

    response = service.submit(
        {
            "task": {
                "task_id": "task-service-1",
                "issue_text": "Inspect parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
                "max_steps": 2,
            }
        },
        mode="local",
    )

    assert isinstance(response, ResultBundle)
    assert response.status == "accepted"
    assert response.verification.accepted is True
    assert response.approval_decisions == ()
    assert isinstance(response.metrics, dict)
    assert response.metrics["steps"] >= 1
    assert isinstance(response.gates, dict)
    assert response.gates["passed"] is True


def test_intake_service_supports_sandbox_mode(tmp_path):
    service = IntakeService(
        model_generate=lambda messages: {"tool": "task.finish", "arguments": {}},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
        sandbox_factory=lambda: FakeSandbox(),
    )

    response = service.submit(
        {
            "task": {
                "task_id": "task-service-2",
                "issue_text": "Inspect parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
                "acceptance_commands": ["pytest -q"],
                "max_steps": 2,
            }
        },
        mode="sandbox",
    )

    assert response.status == "accepted"
    assert response.patch.files_changed_estimate == 1


def test_intake_service_can_persist_manifest(tmp_path, monkeypatch):
    monkeypatch.setenv("ITEREXA_MODEL_FAMILY", "gemma")
    monkeypatch.setenv("ITEREXA_MODEL_CHECKPOINT", "google/gemma-3-27b-it")
    monkeypatch.setenv("ITEREXA_MODEL_REVISION", "0123456789abcdef")
    monkeypatch.setenv("ITEREXA_TOKENIZER_REVISION", "abcdef0123456789")
    monkeypatch.setenv("ITEREXA_MODEL_LICENSE_SOURCE", "https://example.test/model-license")
    monkeypatch.setenv("ITEREXA_ACCEPTED_TERMS_RECORD", "terms-record-v1.json")

    service = IntakeService(
        model_generate=lambda messages: {"tool": "task.finish", "arguments": {}},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
        sandbox_factory=lambda: FakeSandbox(),
    )

    result, manifest_path = service.submit_and_persist_manifest(
        {
            "task": {
                "task_id": "task-service-3",
                "issue_text": "Inspect parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
                "max_steps": 2,
            }
        },
        mode="local",
        manifest_root=str(tmp_path / "registry"),
    )

    assert result.status == "accepted"
    assert manifest_path.exists()


def test_intake_service_writes_audit_log_when_enabled(tmp_path):
    audit_path = tmp_path / "audit" / "events.jsonl"
    service = IntakeService(
        model_generate=lambda messages: {"tool": "task.finish", "arguments": {}},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
        sandbox_factory=lambda: FakeSandbox(),
        audit_log_path=str(audit_path),
    )

    response = service.submit(
        {
            "task": {
                "task_id": "task-service-audit",
                "issue_text": "Inspect parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
                "max_steps": 2,
            }
        },
        mode="local",
    )

    assert response.status == "accepted"
    lines = audit_path.read_text(encoding="utf-8").strip().splitlines()
    assert lines


def test_intake_service_retries_transient_outcome(tmp_path, monkeypatch):
    calls = {"count": 0}

    def _fake_post_task(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return {"task_id": "task-retry", "status": "budget_exhausted", "trajectory_path": None, "bundle": {"task_id": "task-retry", "status": "budget_exhausted", "trajectory_path": None, "verification": {"accepted": False, "hidden_tests_passed": False, "regression_tests_passed": False, "patch_valid": False, "details": "retry"}, "patch": {"unified_diff": "", "files_changed_estimate": 0}}}
        return {"task_id": "task-retry", "status": "accepted", "trajectory_path": None, "bundle": {"task_id": "task-retry", "status": "accepted", "trajectory_path": None, "verification": {"accepted": True, "hidden_tests_passed": True, "regression_tests_passed": True, "patch_valid": True, "details": "ok"}, "patch": {"unified_diff": "", "files_changed_estimate": 0}}}

    monkeypatch.setattr(service_module, "post_task", _fake_post_task)
    service = IntakeService(
        model_generate=lambda messages: {"tool": "task.finish", "arguments": {}},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        max_retries=1,
    )

    response = service.submit(
        {
            "task": {
                "task_id": "task-retry",
                "issue_text": "Retry",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
            }
        }
    )

    assert response.status == "accepted"
    assert calls["count"] == 2


@pytest.mark.parametrize("stop_active", [False, True])
def test_resume_respects_configured_emergency_stop(tmp_path, monkeypatch, stop_active):
    source = tmp_path / "src" / "parser.py"
    source.parent.mkdir()
    source.write_text("x = 1\n", encoding="utf-8")
    action = {
        "tool": "repo.apply_patch",
        "arguments": {"path": "src/parser.py", "old_text": "x = 1\n", "new_text": "x = 2\n"},
    }
    payload = {
        "task_id": "task-service-resume-stop",
        "issue_text": "Change parser",
        "repository_url": "https://github.com/example/project.git",
        "base_commit": "abc123",
        "require_human_approval_actions": ["repo.apply_patch"],
        "max_steps": 3,
    }
    actions = iter([action, {"tool": "task.finish", "arguments": {}}])
    stop = EmergencyStop()
    service = IntakeService(
        model_generate=lambda _: next(actions),
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
        emergency_stop=stop,
    )
    monkeypatch.delenv("ITEREXA_APPROVAL_REPLAY_STORE", raising=False)
    assert service.submit({"task": payload}).status == "paused_for_approval"
    assert source.read_text(encoding="utf-8") == "x = 1\n"

    private_key = Ed25519PrivateKey.generate()
    monkeypatch.setenv(
        "ITEREXA_APPROVAL_PUBLIC_KEYS",
        json.dumps({"security-reviewer": base64.b64encode(private_key.public_key().public_bytes_raw()).decode("ascii")}),
    )
    payload["human_approval"] = create_human_approval(
        action, task_id=payload["task_id"], reviewer="security-reviewer", private_key=private_key
    )
    if stop_active:
        stop.activate("operator stop")

    result = service.resume({"task": payload})

    assert result.status == ("contained" if stop_active else "accepted")
    assert source.read_text(encoding="utf-8") == ("x = 1\n" if stop_active else "x = 2\n")
    trajectory = json.loads((tmp_path / "traces" / f"{payload['task_id']}.json").read_text(encoding="utf-8"))
    if stop_active:
        assert any(event["type"] == "containment_activated" and event["reason"] == "operator stop" for event in trajectory["events"])
        assert not any(event["type"] in {"action_generated", "observation"} for event in trajectory["events"])
