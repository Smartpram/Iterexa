from collections.abc import Iterable


def _required_fields_for_event(event_type: str, descriptor: dict) -> list[str]:
    common = list(descriptor.get("common_required_fields", []))
    task_scoped = list(descriptor.get("task_scoped_required_fields", []))

    if event_type == descriptor.get("type", "audit_schema_descriptor"):
        return common

    return common + task_scoped


def validate_event_against_descriptor(event: dict, descriptor: dict) -> list[str]:
    """Return missing required fields for an event according to descriptor metadata."""
    event_type = str(event.get("type", ""))
    required_fields = _required_fields_for_event(event_type, descriptor)
    return [field for field in required_fields if field not in event]


def validate_event_stream(events: Iterable[dict]) -> list[dict]:
    """Validate a stream of events using the first audit schema descriptor in the stream.

    Returns a list of validation errors with event index and missing fields.
    """
    event_list = list(events)
    descriptor = next((event for event in event_list if event.get("type") == "audit_schema_descriptor"), None)
    if descriptor is None:
        return [{"index": -1, "error": "missing audit_schema_descriptor event"}]

    errors: list[dict] = []
    for index, event in enumerate(event_list):
        missing = validate_event_against_descriptor(event, descriptor)
        if missing:
            errors.append({"index": index, "type": event.get("type", ""), "missing_fields": missing})
    return errors
