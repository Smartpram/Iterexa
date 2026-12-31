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
    tool_calls = sum(event.get("type") == "action_generated" for event in events)
    policy_violations = sum(event.get("type") == "policy_violation" for event in events)
    approval_required = sum(event.get("type") == "approval_required" for event in events)
    approval_granted = sum(event.get("type") == "approval_granted" for event in events)
    security_findings = sum(event.get("type") == "security_finding" for event in events)
    security_gate_rejections = sum(
        event.get("type") == "verification"
        and not event.get("verification", {}).get("security_passed", True)
        for event in events
    )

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
