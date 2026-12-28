from collections.abc import Callable

from iterexa.agent.loop import run_loop
from iterexa.data.intake import validate_task_payload
from iterexa.models.base import ModelProvider
from iterexa.observability.metrics import build_run_metrics
from iterexa.observability.trajectory import TrajectoryRecorder
from iterexa.sandbox.provider import SandboxProvider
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
) -> dict:
    return {
        "task_id": task_id,
        "status": status,
        "trajectory_path": trajectory_path,
        "verification": _serialize_report(report),
        "metrics": metrics,
        "patch": {
            "unified_diff": unified_diff,
            "files_changed_estimate": unified_diff.count("diff --git "),
        },
    }


def run_task(
    task_payload: dict,
    model_generate: Callable[[list[dict]], dict],
    verify: Callable[[], VerificationReport] | None,
    repository_root: str,
    trajectory_root: str = ".trajectories",
    emit_event: Callable[[dict], None] | None = None,
) -> dict:
    """Execute one MVP task end-to-end and persist its trajectory."""
    task = validate_task_payload(task_payload)
    dispatcher = ToolDispatcher(repository_root)
    recorder = TrajectoryRecorder(trajectory_root)

    trajectory_path: str | None = None

    def _record(trajectory: dict) -> None:
        nonlocal trajectory_path
        trajectory_path = str(recorder.write(task.task_id, trajectory))

    verifier = verify or (lambda: verify_in_repository(dispatcher, task.as_dict()))

    result = run_loop(
        task=task.as_dict(),
        model_generate=model_generate,
        sandbox_execute=lambda action: dispatcher.execute(action, task.as_dict()),
        verify=verifier,
        record_trajectory=_record,
        emit_event=emit_event,
    )

    diff_result = dispatcher.execute({"tool": "repo.diff", "arguments": {}}, task.as_dict())
    unified_diff = diff_result.get("diff", "")
    report = result.get("report")

    result["task"] = task.as_dict()
    result["trajectory_path"] = trajectory_path
    metrics = build_run_metrics(result["state"]).as_dict()
    result["bundle"] = _build_result_bundle(
        task_id=task.task_id,
        status=result["status"],
        trajectory_path=trajectory_path,
        report=report,
        unified_diff=unified_diff,
        metrics=metrics,
    )
    return result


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
        )
        snapshot = sandbox.snapshot(sandbox_id)
    finally:
        sandbox.destroy(sandbox_id)

    result["task"] = task_dict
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
