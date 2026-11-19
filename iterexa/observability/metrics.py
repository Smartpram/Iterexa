from dataclasses import dataclass


@dataclass(frozen=True)
class RunMetrics:
    steps: int
    tool_calls: int
    failures: int
    policy_violations: int
    duration_seconds: float | None

    def as_dict(self) -> dict:
        return {
            "steps": self.steps,
            "tool_calls": self.tool_calls,
            "failures": self.failures,
            "policy_violations": self.policy_violations,
            "duration_seconds": self.duration_seconds,
        }


def build_run_metrics(state, duration_seconds: float | None = None) -> RunMetrics:
    events = getattr(state, "recent_events", []) or []
    failures = getattr(state, "failures", []) or []
    tool_calls = 0
    policy_violations = 0

    for event in events:
        action = event.get("action")
        if isinstance(action, dict) and isinstance(action.get("tool"), str):
            tool_calls += 1
        observation = event.get("observation")
        if isinstance(observation, dict) and "policy violation" in str(observation.get("message", "")).lower():
            policy_violations += 1

    for failure in failures:
        if "policy violation" in str(failure).lower():
            policy_violations += 1

    return RunMetrics(
        steps=int(getattr(state, "steps", 0)),
        tool_calls=tool_calls,
        failures=len(failures),
        policy_violations=policy_violations,
        duration_seconds=duration_seconds,
    )
