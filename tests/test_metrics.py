from types import SimpleNamespace

from iterexa.observability.metrics import build_run_metrics


def test_build_run_metrics_counts_tool_calls_and_failures():
    state = SimpleNamespace(
        steps=3,
        recent_events=[
            {"type": "action_generated", "action": {"tool": "repo.read"}},
            {"type": "observation", "action": {"tool": "repo.read"}, "observation": {"status": "ok"}},
            {"type": "action_generated", "action": {"tool": "repo.diff"}},
            {"type": "observation", "action": {"tool": "repo.diff"}, "observation": {"status": "ok"}},
            {"type": "policy_violation"},
        ],
        failures=["policy violation: tool is not allowed"],
    )

    metrics = build_run_metrics(state).as_dict()

    assert metrics["steps"] == 3
    assert metrics["tool_calls"] == 2
    assert metrics["failures"] == 1
    assert metrics["policy_violations"] == 1
    assert metrics["approval_required"] == 0
    assert metrics["approval_granted"] == 0
    assert metrics["security_findings"] == 0
    assert metrics["security_gate_rejections"] == 0


def test_security_metrics_ignore_untyped_failure_text_and_count_structured_events():
    state = SimpleNamespace(
        steps=2,
        recent_events=[
            {"type": "action_generated", "action": {"tool": "task.finish"}},
            {"type": "verification", "verification": {"security_passed": False}},
            {"type": "security_finding", "rule_id": "SEC-PATCH-002"},
        ],
        failures=["security finding: this text is not a structured event"],
    )

    metrics = build_run_metrics(state).as_dict()

    assert metrics["tool_calls"] == 1
    assert metrics["security_findings"] == 1
    assert metrics["security_gate_rejections"] == 1
