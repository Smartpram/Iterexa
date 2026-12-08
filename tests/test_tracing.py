import json

from iterexa.observability.tracing import export_trace_event


def test_export_trace_event_appends_timestamped_json(tmp_path):
    path = export_trace_event(str(tmp_path / "trace.jsonl"), {"type": "task_started", "task_id": "t1"})
    event = json.loads(path.read_text(encoding="utf-8").strip())
    assert event["type"] == "task_started"
    assert event["task_id"] == "t1"
    assert event["timestamp"]
