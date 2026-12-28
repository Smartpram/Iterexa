from dataclasses import dataclass


@dataclass(frozen=True)
class RunMetrics:
    steps: int
    tool_calls: int
    failures: int
    policy_violations: int
    approval_required: int
    approval_granted: int
    security_findings: int
    security_gate_rejections: int
    duration_seconds: float | None

    def as_dict(self) -> dict:
        return {
            "steps": self.steps,
            "tool_calls": self.tool_calls,
            "failures": self.failures,
            "policy_violations": self.policy_violations,
            "approval_required": self.approval_required,
            "approval_granted": self.approval_granted,
            "security_findings": self.security_findings,
            "security_gate_rejections": self.security_gate_rejections,
            "duration_seconds": self.duration_seconds,
        }


def build_run_metrics(state, duration_seconds: float | None = None) -> RunMetrics:
    events = getattr(state, "recent_events", []) or []
    failures = getattr(state, "failures", []) or []
    tool_calls = 0
    policy_violations = 0
    approval_required = 0
    approval_granted = 0
    security_findings = 0
    security_gate_rejections = 0

    for event in events:
        action = event.get("action")
        if isinstance(action, dict) and isinstance(action.get("tool"), str):
            tool_calls += 1
        if event.get("approval") == "required":
            approval_required += 1
        if event.get("approval") == "granted":
            approval_granted += 1
        verification = event.get("verification")
        if isinstance(verification, dict):
            security_findings += len(verification.get("security_findings", ()) or ())
            security_gate_rejections += int(not verification.get("security_passed", True))
        observation = event.get("observation")
        if isinstance(observation, dict) and "policy violation" in str(observation.get("message", "")).lower():
            policy_violations += 1
        if isinstance(observation, dict) and "approval required" in str(observation.get("message", "")).lower():
            approval_required += 1
        if isinstance(observation, dict) and "approval granted" in str(observation.get("message", "")).lower():
            approval_granted += 1
        if isinstance(observation, dict) and "security finding" in str(observation.get("message", "")).lower():
            security_findings += 1
        if isinstance(observation, dict) and "security gate rejection" in str(observation.get("message", "")).lower():
            security_gate_rejections += 1

    for failure in failures:
        if "policy violation" in str(failure).lower():
            policy_violations += 1
        if "approval required" in str(failure).lower():
            approval_required += 1
        if "approval granted" in str(failure).lower():
            approval_granted += 1
        if "security finding" in str(failure).lower():
            security_findings += 1
        if "security gate rejection" in str(failure).lower():
            security_gate_rejections += 1

    return RunMetrics(
        steps=int(getattr(state, "steps", 0)),
        tool_calls=tool_calls,
        failures=len(failures),
        policy_violations=policy_violations,
        approval_required=approval_required,
        approval_granted=approval_granted,
        security_findings=security_findings,
        security_gate_rejections=security_gate_rejections,
        duration_seconds=duration_seconds,
    )
