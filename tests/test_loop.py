from iterexa.agent.loop import run_loop
from iterexa.verifier.report import VerificationReport


def test_loop_accepts_verified_task():
    task = {"task_id": "task-1", "issue_text": "Fix parser", "max_steps": 3}

    result = run_loop(
        task,
        model_generate=lambda _: {"tool": "task.finish", "arguments": {}},
        sandbox_execute=lambda action: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
    )

    assert result["status"] == "accepted"


def test_loop_does_not_accept_when_patch_invalid():
    task = {"task_id": "task-1b", "issue_text": "Fix parser", "max_steps": 2}

    result = run_loop(
        task,
        model_generate=lambda _: {"tool": "task.finish", "arguments": {}},
        sandbox_execute=lambda action: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=False),
    )

    assert result["status"] == "budget_exhausted"
    assert any("patch_valid" in failure for failure in result["state"].failures)


def test_loop_stops_at_budget():
    task = {"task_id": "task-2", "issue_text": "Fix parser", "max_steps": 2}

    result = run_loop(
        task,
        model_generate=lambda _: {"tool": "repo.diff", "arguments": {}},
        sandbox_execute=lambda action: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=False),
    )

    assert result["status"] == "budget_exhausted"


def test_loop_records_trajectory_on_completion():
    task = {"task_id": "task-3", "issue_text": "Fix parser", "max_steps": 3}
    captured = {}

    def _record(trajectory: dict) -> None:
        captured.update(trajectory)

    result = run_loop(
        task,
        model_generate=lambda _: {"tool": "task.finish", "arguments": {}},
        sandbox_execute=lambda action: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        record_trajectory=_record,
    )

    assert result["status"] == "accepted"
    assert captured["task_id"] == "task-3"
    assert captured["status"] == "accepted"
    assert captured["events"]


def test_loop_pauses_when_action_requires_approval():
    task = {"task_id": "task-4", "issue_text": "Fix parser", "max_steps": 3}

    result = run_loop(
        task,
        model_generate=lambda _: {"tool": "repo.read", "arguments": {"path": "src/a.py"}, "requires_approval": True},
        sandbox_execute=lambda action: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
    )

    assert result["status"] == "paused_for_approval"
    assert result["pending_action"]["requires_approval"] is True


def test_loop_stops_on_wall_clock_timeout():
    task = {
        "task_id": "task-5",
        "issue_text": "Fix parser",
        "max_steps": 10,
        "max_wall_seconds": 1,
    }
    clock = iter([0.0, 0.5, 1.2, 1.2])

    result = run_loop(
        task,
        model_generate=lambda _: {"tool": "repo.diff", "arguments": {}},
        sandbox_execute=lambda action: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=False),
        now_seconds=lambda: next(clock),
    )

    assert result["status"] == "wall_timeout"


def test_loop_recovers_after_policy_violation_and_accepts():
    task = {"task_id": "task-6", "issue_text": "Fix parser", "max_steps": 4}
    actions = iter(
        [
            {"tool": "git.push", "arguments": {}},
            {"tool": "task.finish", "arguments": {}},
        ]
    )

    result = run_loop(
        task,
        model_generate=lambda _: next(actions),
        sandbox_execute=lambda action: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
    )

    assert result["status"] == "accepted"
    assert any("policy violation" in msg for msg in result["state"].failures)


def test_loop_emits_structured_events():
    task = {"task_id": "task-7", "issue_text": "Fix parser", "max_steps": 2}
    events = []

    result = run_loop(
        task,
        model_generate=lambda _: {"tool": "task.finish", "arguments": {}},
        sandbox_execute=lambda action: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        emit_event=events.append,
    )

    assert result["status"] == "accepted"
    assert any(event["type"] == "task_started" for event in events)
    assert any(event["type"] == "action_generated" for event in events)
    assert any(event["type"] == "verification" for event in events)
    assert any(event["type"] == "task_finished" and event["status"] == "accepted" for event in events)
    assert all(event.get("audit_schema_version") == 1 for event in events)


def test_loop_emits_verification_telemetry_fields():
    task = {"task_id": "task-8", "issue_text": "Fix parser", "max_steps": 2}
    events = []

    result = run_loop(
        task,
        model_generate=lambda _: {"tool": "task.finish", "arguments": {}},
        sandbox_execute=lambda action: {"status": "ok"},
        verify=lambda: VerificationReport(
            accepted=True,
            patch_valid=True,
            acceptance_attempts_total=4,
            acceptance_backoff_seconds_total=9,
        ),
        emit_event=events.append,
    )

    assert result["status"] == "accepted"
    verification_events = [event for event in events if event["type"] == "verification"]
    assert verification_events
    assert verification_events[0]["acceptance_attempts_total"] == 4
    assert verification_events[0]["acceptance_backoff_seconds_total"] == 9


def test_loop_emits_an_audit_event_for_each_security_finding():
    task = {"task_id": "task-security-findings", "issue_text": "Fix parser", "max_steps": 1}
    events = []

    result = run_loop(
        task,
        model_generate=lambda _: {"tool": "task.finish", "arguments": {}},
        sandbox_execute=lambda action: {"status": "ok"},
        verify=lambda: VerificationReport(
            accepted=False,
            patch_valid=True,
            security_passed=False,
            security_blocking_rule_ids=("SEC-PATCH-002",),
            security_findings=({"rule_id": "SEC-PATCH-002", "severity": "high", "message": "credential detected"},),
        ),
        emit_event=events.append,
    )

    finding_events = [event for event in events if event["type"] == "security_finding"]
    assert result["status"] == "budget_exhausted"
    assert len(finding_events) == 1
    assert finding_events[0]["rule_id"] == "SEC-PATCH-002"
    assert finding_events[0]["task_id"] == task["task_id"]
    assert finding_events[0]["audit_schema_version"] == 1


def test_loop_emits_audit_schema_descriptor_event_first():
    task = {"task_id": "task-9", "issue_text": "Fix parser", "max_steps": 1}
    events = []

    result = run_loop(
        task,
        model_generate=lambda _: {"tool": "task.finish", "arguments": {}},
        sandbox_execute=lambda action: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        emit_event=events.append,
    )

    assert result["status"] == "accepted"
    assert events
    assert events[0]["type"] == "audit_schema_descriptor"
    assert events[0]["schema"] == "iterexa.audit"
    assert events[0]["version"] == 1
    assert events[0]["common_required_fields"] == ["type", "audit_schema_version"]
    assert events[0]["task_scoped_required_fields"] == ["task_id"]
    assert events[0]["verification_telemetry_fields"] == [
        "acceptance_attempts_total",
        "acceptance_backoff_seconds_total",
    ]
    assert events[0]["audit_schema_version"] == 1
