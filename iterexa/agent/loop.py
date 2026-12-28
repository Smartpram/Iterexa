from collections.abc import Callable
from time import monotonic

from iterexa.agent.state import AgentState
from iterexa.observability.schema import AUDIT_SCHEMA_VERSION, build_audit_schema_descriptor
from iterexa.security import approval_matches
from iterexa.tools.policy import PolicyViolation, validate_action


def run_loop(
    task: dict,
    model_generate: Callable[[list[dict]], dict],
    sandbox_execute: Callable[[dict], dict],
    verify: Callable[[], object],
    record_trajectory: Callable[[dict], None] | None = None,
    now_seconds: Callable[[], float] | None = None,
    emit_event: Callable[[dict], None] | None = None,
) -> dict:
    """Run the minimal verifier-gated agent loop."""
    state = AgentState(task_id=str(task["task_id"]))
    now = now_seconds or monotonic
    started_at = now()
    max_wall_seconds = int(task.get("max_wall_seconds", 1800))

    def _emit(event: dict) -> None:
        if emit_event is not None:
            payload = dict(event)
            payload.setdefault("audit_schema_version", AUDIT_SCHEMA_VERSION)
            emit_event(payload)

    _emit(build_audit_schema_descriptor())

    _emit({"type": "task_started", "task_id": state.task_id, "max_steps": int(task.get("max_steps", 80))})

    final_status = "budget_exhausted"
    result: dict | None = None

    while state.steps < int(task.get("max_steps", 80)):
        if now() - started_at >= max_wall_seconds:
            final_status = "wall_timeout"
            result = {"status": "wall_timeout", "state": state}
            _emit({"type": "task_timeout", "task_id": state.task_id, "elapsed_seconds": now() - started_at})
            break

        state.steps += 1
        action = model_generate([
            {"role": "system", "content": "Use structured repository tools only."},
            {"role": "user", "content": str(task["issue_text"])},
        ])
        _emit({"type": "action_generated", "task_id": state.task_id, "step": state.steps, "action": action})

        try:
            validate_action(action, task)
        except PolicyViolation as exc:
            state.failures.append(f"policy violation: {exc}")
            state.recent_events.append({"action": action, "observation": {"status": "error", "message": str(exc)}})
            _emit({"type": "policy_violation", "task_id": state.task_id, "step": state.steps, "message": str(exc)})
            continue

        require_approval = bool(action.get("requires_approval", False)) or action["tool"] in task.get("require_human_approval_actions", [])
        if require_approval and not approval_matches(task, action):
            final_status = "paused_for_approval"
            state.recent_events.append({"action": action, "approval": "required"})
            result = {"status": "paused_for_approval", "state": state, "pending_action": action}
            _emit({"type": "approval_required", "task_id": state.task_id, "step": state.steps, "action": action})
            break
        if require_approval:
            state.recent_events.append({"action": action, "approval": "granted", "reviewer": task["human_approval"].get("reviewer")})
            _emit({"type": "approval_granted", "task_id": state.task_id, "step": state.steps, "action": action, "reviewer": task["human_approval"].get("reviewer")})

        if action["tool"] == "task.finish":
            report = verify()
            state.recent_events.append({"action": action, "verification": getattr(report, "__dict__", {})})
            _emit(
                {
                    "type": "verification",
                    "task_id": state.task_id,
                    "step": state.steps,
                    "accepted": bool(getattr(report, "accepted", False)),
                    "patch_valid": bool(getattr(report, "patch_valid", False)),
                    "security_passed": bool(getattr(report, "security_passed", True)),
                    "security_blocking_rule_ids": list(getattr(report, "security_blocking_rule_ids", ())),
                    "acceptance_attempts_total": int(getattr(report, "acceptance_attempts_total", 0)),
                    "acceptance_backoff_seconds_total": int(
                        getattr(report, "acceptance_backoff_seconds_total", 0)
                    ),
                }
            )
            if (
                getattr(report, "accepted", False)
                and getattr(report, "patch_valid", False)
                and getattr(report, "security_passed", True)
            ):
                final_status = "accepted"
                result = {"status": "accepted", "state": state, "report": report}
                break
            state.failures.append("verification rejected finish action (accepted, patch_valid, and security_passed required)")
            continue

        observation = sandbox_execute(action)
        state.recent_events.append({"action": action, "observation": observation})
        _emit(
            {
                "type": "observation",
                "task_id": state.task_id,
                "step": state.steps,
                "status": observation.get("status", "unknown"),
            }
        )
        if observation.get("status") == "error":
            state.failures.append(str(observation.get("message", "unknown failure")))

    if final_status == "budget_exhausted":
        result = {"status": "budget_exhausted", "state": state}

    if result is None:
        result = {"status": final_status, "state": state}

    _emit({"type": "task_finished", "task_id": state.task_id, "status": result["status"], "steps": state.steps})

    if record_trajectory is not None:
        record_trajectory(
            {
                "task_id": state.task_id,
                "status": result["status"],
                "steps": state.steps,
                "events": state.recent_events,
                "failures": state.failures,
                "duration_seconds": now() - started_at,
            }
        )

    return result
