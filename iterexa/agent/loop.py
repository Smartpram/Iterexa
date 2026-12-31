from collections.abc import Callable
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from time import monotonic

from iterexa.agent.state import AgentState
from iterexa.observability.schema import AUDIT_SCHEMA_VERSION, build_audit_schema_descriptor
from iterexa.security import ApprovalReplayStore, approval_matches
from iterexa.security_containment import EmergencyStop
from iterexa.tools.policy import PolicyViolation, validate_action


def run_loop(
    task: dict,
    model_generate: Callable[[list[dict]], dict],
    sandbox_execute: Callable[[dict], dict],
    verify: Callable[[], object],
    record_trajectory: Callable[[dict], None] | None = None,
    now_seconds: Callable[[], float] | None = None,
    emit_event: Callable[[dict], None] | None = None,
    approval_public_keys: dict[str, Ed25519PublicKey] | None = None,
    approval_replay_store: ApprovalReplayStore | None = None,
    emergency_stop: EmergencyStop | None = None,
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

    def _record(event: dict) -> None:
        state.recent_events.append(dict(event))

    _emit(build_audit_schema_descriptor())

    _emit({"type": "task_started", "task_id": state.task_id, "max_steps": int(task.get("max_steps", 80))})

    final_status = "budget_exhausted"
    result: dict | None = None
    consumed_approval_signatures: set[str] = set()

    while state.steps < int(task.get("max_steps", 80)):
        if emergency_stop is not None and emergency_stop.is_active():
            state.steps += 1
            containment = emergency_stop.state()
            final_status = "contained"
            event = {
                "type": "containment_activated",
                "task_id": state.task_id,
                "step": state.steps,
                "reason": containment.reason,
            }
            _record(event)
            _emit(event)
            result = {"status": final_status, "state": state}
            break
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
        _record({"type": "action_generated", "task_id": state.task_id, "step": state.steps, "action": action})
        _emit({"type": "action_generated", "task_id": state.task_id, "step": state.steps, "action": action})

        try:
            validate_action(action, task)
        except PolicyViolation as exc:
            state.failures.append(f"policy violation: {exc}")
            event = {"type": "policy_violation", "task_id": state.task_id, "step": state.steps, "message": str(exc)}
            _record(event)
            _emit(event)
            continue

        require_approval = bool(action.get("requires_approval", False)) or action["tool"] in task.get("require_human_approval_actions", [])
        approval_record = task.get("human_approval")
        approval_signature = approval_record.get("signature") if isinstance(approval_record, dict) else None
        approval_valid = approval_matches(task, action, public_keys=approval_public_keys)
        approval_replayed = isinstance(approval_signature, str) and approval_signature in consumed_approval_signatures
        if require_approval and approval_valid and not approval_replayed and approval_replay_store is not None:
            approval_replayed = not approval_replay_store.consume(
                signature=approval_signature,
                task_id=state.task_id,
                action_fingerprint=approval_record["action_fingerprint"],
                expires_at=approval_record["expires_at"],
            )
        if require_approval and (not approval_valid or approval_replayed):
            final_status = "paused_for_approval"
            event = {
                "type": "approval_required",
                "task_id": state.task_id,
                "step": state.steps,
                "action": action,
                "reason": "approval_replayed" if approval_replayed else "approval_missing_or_invalid",
            }
            _record(event)
            result = {"status": "paused_for_approval", "state": state, "pending_action": action}
            _emit(event)
            break
        if require_approval:
            consumed_approval_signatures.add(approval_signature)
            event = {
                "type": "approval_granted",
                "task_id": state.task_id,
                "step": state.steps,
                "action": action,
                "reviewer": task["human_approval"].get("reviewer"),
            }
            _record(event)
            _emit(event)

        if emergency_stop is not None and emergency_stop.is_active():
            containment = emergency_stop.state()
            final_status = "contained"
            event = {
                "type": "containment_activated",
                "task_id": state.task_id,
                "step": state.steps,
                "reason": containment.reason,
            }
            _record(event)
            _emit(event)
            result = {"status": final_status, "state": state}
            break

        if action["tool"] == "task.finish":
            report = verify()
            verification = getattr(report, "__dict__", {})
            verification_event = {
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
            _record({"type": "verification", "task_id": state.task_id, "step": state.steps, "verification": verification})
            _emit(verification_event)
            for finding in getattr(report, "security_findings", ()):
                finding_event = {
                    "type": "security_finding",
                    "task_id": state.task_id,
                    "step": state.steps,
                    **dict(finding),
                }
                _record(finding_event)
                _emit(finding_event)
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
        _record({"type": "observation", "task_id": state.task_id, "step": state.steps, "action": action, "observation": observation})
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
