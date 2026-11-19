from iterexa.agent.orchestrator import TaskOrchestrator


def test_orchestrator_returns_on_first_acceptance():
    orchestrator = TaskOrchestrator(lambda payload: {"status": "accepted"}, max_retries=2)

    result = orchestrator.run({"task_id": "t1"})

    assert result["status"] == "accepted"
    assert result["attempt"] == 1


def test_orchestrator_retries_budget_exhausted_then_accepts():
    calls = {"count": 0}

    def run_once(payload: dict) -> dict:
        calls["count"] += 1
        if calls["count"] == 1:
            return {"status": "budget_exhausted"}
        return {"status": "accepted"}

    orchestrator = TaskOrchestrator(run_once, max_retries=2)
    result = orchestrator.run({"task_id": "t2"})

    assert result["status"] == "accepted"
    assert result["attempt"] == 2


def test_orchestrator_returns_last_error_after_retry_budget():
    def run_once(payload: dict) -> dict:
        raise RuntimeError("sandbox failure")

    orchestrator = TaskOrchestrator(run_once, max_retries=1)
    result = orchestrator.run({"task_id": "t3"})

    assert result["status"] == "runtime_error"
    assert "sandbox failure" in result["error"]
    assert result["attempt"] == 2


def test_orchestrator_does_not_retry_paused_for_approval():
    orchestrator = TaskOrchestrator(lambda payload: {"status": "paused_for_approval"}, max_retries=2)
    result = orchestrator.run({"task_id": "t4"})

    assert result["status"] == "paused_for_approval"
    assert result["attempt"] == 1


def test_orchestrator_emits_retry_events():
    calls = {"count": 0}
    events = []

    def run_once(payload: dict) -> dict:
        calls["count"] += 1
        if calls["count"] == 1:
            return {"status": "budget_exhausted"}
        return {"status": "accepted"}

    result = TaskOrchestrator(run_once, max_retries=1, emit_event=events.append).run({"task_id": "t5"})

    assert result["status"] == "accepted"
    assert any(event["type"] == "orchestration_started" for event in events)
    assert any(event["type"] == "orchestration_retry" for event in events)
    assert any(event["type"] == "orchestration_finished" and event["status"] == "accepted" for event in events)
    assert any(event["type"] == "audit_schema_descriptor" for event in events)
    assert all(event.get("audit_schema_version") == 1 for event in events)
