from iterexa.agent.loop import run_loop
from iterexa.security_containment import EmergencyStop
from iterexa.verifier.report import VerificationReport


def test_emergency_stop_blocks_model_action_generation():
    stop = EmergencyStop()
    stop.activate("critical security finding")
    generated = []

    result = run_loop(
        {"task_id": "contained-1", "issue_text": "Fix parser", "max_steps": 2},
        model_generate=lambda _: generated.append(True) or {"tool": "task.finish", "arguments": {}},
        sandbox_execute=lambda _: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        emergency_stop=stop,
    )

    assert result["status"] == "contained"
    assert generated == []
    assert any(event["type"] == "containment_activated" for event in result["state"].recent_events)


def test_emergency_stop_blocks_execution_after_action_generation():
    stop = EmergencyStop()
    executed = []

    def generate(_):
        stop.activate("operator quarantine")
        return {"tool": "repo.read", "arguments": {"path": "src/a.py"}}

    result = run_loop(
        {"task_id": "contained-2", "issue_text": "Inspect parser", "max_steps": 2},
        model_generate=generate,
        sandbox_execute=lambda action: executed.append(action) or {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        emergency_stop=stop,
    )

    assert result["status"] == "contained"
    assert executed == []
