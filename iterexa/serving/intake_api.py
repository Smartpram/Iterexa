from collections.abc import Callable

from iterexa.agent.runtime import run_task, run_task_in_sandbox
from iterexa.sandbox.provider import SandboxProvider
from iterexa.serving.contracts import TaskRequestEnvelope, TaskResponseEnvelope
from iterexa.verifier.report import VerificationReport
from iterexa.security_containment import EmergencyStop


def post_task(
    request: dict,
    *,
    model_generate: Callable[[list[dict]], dict],
    verify: Callable[[], VerificationReport],
    repository_root: str,
    trajectory_root: str = ".trajectories",
    mode: str = "local",
    sandbox_factory: Callable[[], SandboxProvider] | None = None,
    emit_event: Callable[[dict], None] | None = None,
    emergency_stop: EmergencyStop | None = None,
) -> dict:
    """Handle one intake request and return a normalized task result payload."""
    envelope = TaskRequestEnvelope.from_dict(request)
    payload = envelope.task

    if mode == "sandbox":
        if sandbox_factory is None:
            raise ValueError("sandbox_factory is required for sandbox mode")
        result = run_task_in_sandbox(
            task_payload=payload,
            model_generate=model_generate,
            sandbox=sandbox_factory(),
            trajectory_root=trajectory_root,
            emit_event=emit_event,
            emergency_stop=emergency_stop,
        )
    elif mode == "local":
        result = run_task(
            task_payload=payload,
            model_generate=model_generate,
            verify=verify,
            repository_root=repository_root,
            trajectory_root=trajectory_root,
            emit_event=emit_event,
            emergency_stop=emergency_stop,
        )
    else:
        raise ValueError("mode must be 'local' or 'sandbox'")

    response = TaskResponseEnvelope(
        task_id=str(result.get("task", {}).get("task_id", payload.get("task_id", "unknown-task"))),
        status=result["status"],
        trajectory_path=result.get("trajectory_path"),
        bundle=result["bundle"],
    )
    return response.as_dict()
