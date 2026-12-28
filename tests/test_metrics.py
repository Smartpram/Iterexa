from types import SimpleNamespace

from iterexa.observability.metrics import build_run_metrics


def test_build_run_metrics_counts_tool_calls_and_failures():
    state = SimpleNamespace(
        steps=3,
        recent_events=[
            {"action": {"tool": "repo.read"}, "observation": {"status": "ok"}},
            {"action": {"tool": "repo.diff"}, "observation": {"status": "ok"}},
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
