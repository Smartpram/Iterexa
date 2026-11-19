from iterexa.observability.schema import build_audit_schema_descriptor
from iterexa.observability.validator import validate_event_against_descriptor, validate_event_stream


def test_validate_event_against_descriptor_accepts_descriptor_event_without_task_id():
    descriptor = build_audit_schema_descriptor()

    missing = validate_event_against_descriptor(descriptor, descriptor)

    assert missing == []


def test_validate_event_against_descriptor_requires_task_id_for_task_scoped_event():
    descriptor = build_audit_schema_descriptor()
    event = {
        "type": "task_started",
        "audit_schema_version": 1,
    }

    missing = validate_event_against_descriptor(event, descriptor)

    assert missing == ["task_id"]


def test_validate_event_stream_reports_missing_descriptor():
    errors = validate_event_stream([
        {"type": "task_started", "task_id": "t1", "audit_schema_version": 1},
    ])

    assert errors == [{"index": -1, "error": "missing audit_schema_descriptor event"}]


def test_validate_event_stream_reports_missing_fields_by_index():
    descriptor = build_audit_schema_descriptor()
    events = [
        descriptor,
        {"type": "task_started", "audit_schema_version": 1},
        {"type": "task_finished", "task_id": "t1", "audit_schema_version": 1},
    ]

    errors = validate_event_stream(events)

    assert len(errors) == 1
    assert errors[0]["index"] == 1
    assert errors[0]["type"] == "task_started"
    assert errors[0]["missing_fields"] == ["task_id"]
