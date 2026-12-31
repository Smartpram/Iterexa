from collections.abc import Callable
from dataclasses import fields
import os
import json
from pathlib import Path

from iterexa.agent.loop import run_loop
from iterexa.data.intake import validate_task_payload
from iterexa.data.schemas import Task
from iterexa.models.base import ModelProvider
from iterexa.observability.metrics import build_run_metrics
from iterexa.observability.trajectory import TrajectoryRecorder
from iterexa.sandbox.provider import SandboxProvider
from iterexa.security import ApprovalReplayStore, action_fingerprint, load_approval_public_keys
from iterexa.security_containment import EmergencyStop
from iterexa.tools.dispatcher import ToolDispatcher
from iterexa.tools.schema import TOOLS
from iterexa.verifier.report import VerificationReport
from iterexa.verifier.runtime import verify_in_repository, verify_in_sandbox


def _serialize_report(report: VerificationReport | None) -> dict:
    if report is None:
        return {
            "accepted": False,
            "hidden_tests_passed": False,
            "regression_tests_passed": False,
            "patch_valid": False,
            "details": "no verification report",
        }

    return {
        "accepted": bool(getattr(report, "accepted", False)),
        "hidden_tests_passed": bool(getattr(report, "hidden_tests_passed", False)),
        "regression_tests_passed": bool(getattr(report, "regression_tests_passed", False)),
        "patch_valid": bool(getattr(report, "patch_valid", False)),
        "details": str(getattr(report, "details", "")),
        "acceptance_attempts_total": int(getattr(report, "acceptance_attempts_total", 0)),
        "acceptance_backoff_seconds_total": int(getattr(report, "acceptance_backoff_seconds_total", 0)),
        "security_passed": bool(getattr(report, "security_passed", True)),
        "security_blocking_rule_ids": list(getattr(report, "security_blocking_rule_ids", ())),
        "security_findings": [dict(finding) for finding in getattr(report, "security_findings", ())],
    }


def _build_result_bundle(
    task_id: str,
    status: str,
    trajectory_path: str | None,
    report: VerificationReport | None,
    unified_diff: str,
    metrics: dict,
    approval_decisions: tuple[dict, ...] = (),
) -> dict:
    return {
        "task_id": task_id,
        "status": status,
        "trajectory_path": trajectory_path,
        "verification": _serialize_report(report),
        "metrics": metrics,
        "approval_decisions": list(approval_decisions),
        "patch": {
            "unified_diff": unified_diff,
            "files_changed_estimate": unified_diff.count("diff --git "),
        },
    }


def _approval_decisions(state) -> tuple[dict, ...]:
    decisions = []
    for event in getattr(state, "recent_events", ()):
        if event.get("type") not in {"approval_required", "approval_granted"}:
            continue
        action = event.get("action")
        decision = {
            "status": "granted" if event["type"] == "approval_granted" else "required",
            "step": event.get("step"),
        }
        if isinstance(action, dict):
            decision["action_fingerprint"] = action_fingerprint(action)
        if isinstance(event.get("reviewer"), str):
            decision["reviewer"] = event["reviewer"]
        decisions.append(decision)
    return tuple(decisions)


def _public_task_payload(task: dict) -> dict:
    """Copy task data while removing approval authentication material."""
    public_task = dict(task)
    public_task.pop("human_approval_secret", None)
    approval = public_task.get("human_approval")
    if isinstance(approval, dict):
        public_approval = dict(approval)
        public_approval.pop("signature", None)
        public_task["human_approval"] = public_approval
    return public_task


def _approval_replay_store() -> ApprovalReplayStore | None:
    path = os.getenv("ITEREXA_APPROVAL_REPLAY_STORE")
    return ApprovalReplayStore(path) if path else None


def _task_config(task: Task) -> dict:
    config = task.as_dict()
    config.pop("human_approval", None)
    return config


def _validated_task_config(snapshot: object) -> dict:
    """Require a complete, normalized task snapshot, without approval material."""
    config_fields = [field for field in fields(Task) if field.name != "human_approval"]
    if not isinstance(snapshot, dict) or set(snapshot) != {field.name for field in config_fields}:
        raise ValueError("paused task config is missing or malformed")
    for field in config_fields:
        value = snapshot[field.name]
        if field.type is str:
            valid = isinstance(value, str)
        elif field.type is int:
            valid = type(value) is int
        elif field.type == list[str]:
            valid = isinstance(value, list) and all(isinstance(item, str) for item in value)
        else:
            valid = False
        if not valid:
            raise ValueError("paused task config is missing or malformed")
    try:
        normalized = _task_config(validate_task_payload(snapshot))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValueError("paused task config is missing or malformed") from exc
    if snapshot != normalized:
        raise ValueError("paused task config is missing or malformed")
    return normalized


def run_task(
    task_payload: dict,
    model_generate: Callable[[list[dict]], dict],
    verify: Callable[[], VerificationReport] | None,
    repository_root: str,
    trajectory_root: str = ".trajectories",
    emit_event: Callable[[dict], None] | None = None,
    emergency_stop: EmergencyStop | None = None,
) -> dict:
    """Execute one MVP task end-to-end and persist its trajectory."""
    task = validate_task_payload(task_payload)
    dispatcher = ToolDispatcher(repository_root)
    recorder = TrajectoryRecorder(trajectory_root)
    task_config = _task_config(task)

    trajectory_path: str | None = None

    def _record(trajectory: dict) -> None:
        nonlocal trajectory_path
        if trajectory.get("status") == "paused_for_approval":
            trajectory["task_config"] = task_config
        trajectory_path = str(recorder.write(task.task_id, trajectory))

    verifier = verify or (lambda: verify_in_repository(dispatcher, task.as_dict()))

    result = run_loop(
        task=task.as_dict(),
        model_generate=model_generate,
        sandbox_execute=lambda action: dispatcher.execute(action, task.as_dict()),
        verify=verifier,
        record_trajectory=_record,
        emit_event=emit_event,
        approval_public_keys=load_approval_public_keys(),
        approval_replay_store=_approval_replay_store(),
        emergency_stop=emergency_stop,
    )

    diff_result = dispatcher.execute({"tool": "repo.diff", "arguments": {}}, task.as_dict())
    unified_diff = diff_result.get("diff", "")
    report = result.get("report")

    result["task"] = _public_task_payload(task.as_dict())
    result["trajectory_path"] = trajectory_path
    metrics = build_run_metrics(result["state"]).as_dict()
    result["bundle"] = _build_result_bundle(
        task_id=task.task_id,
        status=result["status"],
        trajectory_path=trajectory_path,
        report=report,
        unified_diff=unified_diff,
        metrics=metrics,
        approval_decisions=_approval_decisions(result["state"]),
    )
    return result


def resume_task(
    task_payload: dict,
    model_generate: Callable[[list[dict]], dict],
    verify: Callable[[], VerificationReport] | None,
    repository_root: str,
    trajectory_root: str = ".trajectories",
    emit_event: Callable[[dict], None] | None = None,
    emergency_stop: EmergencyStop | None = None,
) -> dict:
    """Resume a local paused task using only its persisted approval-required action."""
    task = validate_task_payload(task_payload)
    trajectory_path = Path(trajectory_root) / f"{task.task_id}.json"
    try:
        trajectory = json.loads(trajectory_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("paused task trajectory is unavailable or invalid") from exc

    if not isinstance(trajectory, dict) or trajectory.get("task_id") != task.task_id or trajectory.get("status") != "paused_for_approval":
        raise ValueError("task does not have a resumable approval pause")
    snapshot = _validated_task_config(trajectory.get("task_config"))
    # Compare JSON representations so values such as True and 1 cannot compare equal.
    if json.dumps(snapshot, sort_keys=True) != json.dumps(_task_config(task), sort_keys=True):
        raise ValueError("resume task config does not match paused task config")
    events = trajectory.get("events")
    if not isinstance(events, list) or any(not isinstance(event, dict) for event in events):
        raise ValueError("paused task has no persisted approval action")
    pending_events = [event for event in events if event.get("type") == "approval_required"]
    if not pending_events or not isinstance(pending_events[-1].get("action"), dict):
        raise ValueError("paused task has no persisted approval action")
    pending_action = pending_events[-1]["action"]
    actions = iter([pending_action])

    def _model_generate(messages: list[dict]) -> dict:
        try:
            return next(actions)
        except StopIteration:
            return model_generate(messages)

    return run_task(
        task_payload={**snapshot, "human_approval": task.as_dict()["human_approval"]},
        model_generate=_model_generate,
        verify=verify,
        repository_root=repository_root,
        trajectory_root=trajectory_root,
        emit_event=emit_event,
        emergency_stop=emergency_stop,
    )


def run_task_with_model_provider(
    task_payload: dict,
    model_provider: ModelProvider,
    verify: Callable[[], VerificationReport] | None,
    repository_root: str,
    trajectory_root: str = ".trajectories",
    emit_event: Callable[[dict], None] | None = None,
) -> dict:
    return run_task(
        task_payload=task_payload,
        model_generate=lambda messages: model_provider.next_action(messages, TOOLS),
        verify=verify,
        repository_root=repository_root,
        trajectory_root=trajectory_root,
        emit_event=emit_event,
    )


def run_task_in_sandbox(
    task_payload: dict,
    model_generate: Callable[[list[dict]], dict],
    sandbox: SandboxProvider,
    trajectory_root: str = ".trajectories",
    emit_event: Callable[[dict], None] | None = None,
    emergency_stop: EmergencyStop | None = None,
) -> dict:
    """Execute one task with a SandboxProvider lifecycle and in-sandbox verification."""
    task = validate_task_payload(task_payload)
    recorder = TrajectoryRecorder(trajectory_root)
    task_dict = task.as_dict()

    trajectory_path: str | None = None
    snapshot: dict = {"unified_diff": ""}
    sandbox_id = sandbox.create(task_dict)
    try:
        def _record(trajectory: dict) -> None:
            nonlocal trajectory_path
            trajectory_path = str(recorder.write(task.task_id, trajectory))

        result = run_loop(
            task=task_dict,
            model_generate=model_generate,
            sandbox_execute=lambda action: sandbox.execute(sandbox_id, action),
            verify=lambda: verify_in_sandbox(sandbox, sandbox_id, task_dict),
            record_trajectory=_record,
            emit_event=emit_event,
            approval_public_keys=load_approval_public_keys(),
            approval_replay_store=_approval_replay_store(),
            emergency_stop=emergency_stop,
        )
        snapshot = sandbox.snapshot(sandbox_id)
    finally:
        sandbox.destroy(sandbox_id)

    result["task"] = _public_task_payload(task_dict)
    result["trajectory_path"] = trajectory_path
    result["sandbox_id"] = sandbox_id
    metrics = build_run_metrics(result["state"]).as_dict()
    result["bundle"] = _build_result_bundle(
        task_id=task.task_id,
        status=result["status"],
        trajectory_path=trajectory_path,
        report=result.get("report"),
        unified_diff=str(snapshot.get("unified_diff", "")),
        metrics=metrics,
        approval_decisions=_approval_decisions(result["state"]),
    )
    return result


def run_task_in_sandbox_with_model_provider(
    task_payload: dict,
    model_provider: ModelProvider,
    sandbox: SandboxProvider,
    trajectory_root: str = ".trajectories",
    emit_event: Callable[[dict], None] | None = None,
) -> dict:
    return run_task_in_sandbox(
        task_payload=task_payload,
        model_generate=lambda messages: model_provider.next_action(messages, TOOLS),
        sandbox=sandbox,
        trajectory_root=trajectory_root,
        emit_event=emit_event,
    )
