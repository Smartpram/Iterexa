import pytest

from iterexa.serving.intake_api import post_task
from iterexa.verifier.report import VerificationReport


class FakeSandbox:
    def __init__(self) -> None:
        self.destroyed = []

    def create(self, task: dict) -> str:
        return "sandbox-api-1"

    def execute(self, sandbox_id: str, action: dict) -> dict:
        if action["tool"] == "shell.exec":
            return {"status": "ok", "exit_code": 0, "stdout": "ok", "stderr": ""}
        return {"status": "ok"}

    def snapshot(self, sandbox_id: str) -> dict:
        return {"status": "ok", "exit_code": 0, "untracked_status": "clean", "unified_diff": "diff --git a/src/a.py b/src/a.py\n"}

    def destroy(self, sandbox_id: str) -> None:
        self.destroyed.append(sandbox_id)


def test_post_task_local_mode_returns_bundle(tmp_path):
    payload = {
        "task": {
            "task_id": "task-api-local",
            "issue_text": "Inspect parser",
            "repository_url": "https://github.com/example/project.git",
            "base_commit": "abc123",
            "max_steps": 2,
        }
    }

    result = post_task(
        payload,
        model_generate=lambda messages: {"tool": "task.finish", "arguments": {}},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
        mode="local",
    )

    assert result["status"] == "accepted"
    assert result["bundle"]["verification"]["accepted"] is True


def test_post_task_sandbox_mode_routes_via_factory(tmp_path):
    payload = {
        "task": {
            "task_id": "task-api-sandbox",
            "issue_text": "Inspect parser",
            "repository_url": "https://github.com/example/project.git",
            "base_commit": "abc123",
            "acceptance_commands": ["pytest -q"],
            "max_steps": 2,
        }
    }

    sandbox = FakeSandbox()

    result = post_task(
        payload,
        model_generate=lambda messages: {"tool": "task.finish", "arguments": {}},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        repository_root=str(tmp_path),
        trajectory_root=str(tmp_path / "traces"),
        mode="sandbox",
        sandbox_factory=lambda: sandbox,
    )

    assert result["status"] == "accepted"
    assert result["bundle"]["patch"]["files_changed_estimate"] == 1
    assert sandbox.destroyed == ["sandbox-api-1"]


def test_post_task_rejects_invalid_request_shape(tmp_path):
    with pytest.raises(ValueError, match="request.task"):
        post_task(
            {"not_task": {}},
            model_generate=lambda messages: {"tool": "task.finish", "arguments": {}},
            verify=lambda: VerificationReport(accepted=True, patch_valid=True),
            repository_root=str(tmp_path),
        )
