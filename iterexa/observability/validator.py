from collections.abc import Iterable
from hashlib import sha256
import json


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


def _validate_hash_chain(events: list[dict], *, require_chain: bool = False) -> list[dict]:
    chained = require_chain or any(
        "previous_hash" in event or "event_hash" in event for event in events
    )
    if not chained:
        return []

    errors = []
    for index, event in enumerate(events):
        if not isinstance(event.get("previous_hash"), str) or not isinstance(event.get("event_hash"), str):
            errors.append({"index": index, "error": "audit chain fields missing or invalid"})
            continue
        expected_previous = "0" * 64 if index == 0 else events[index - 1].get("event_hash")
        if event["previous_hash"] != expected_previous:
            errors.append({"index": index, "error": "audit hash chain is broken"})
        unsigned = dict(event)
        unsigned.pop("event_hash")
        canonical = json.dumps(unsigned, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        expected_hash = sha256(canonical.encode("utf-8")).hexdigest()
        if event["event_hash"] != expected_hash:
            errors.append({"index": index, "error": "audit event hash mismatch"})
    return errors


def validate_event_stream(
    events: Iterable[dict], *, require_terminal: bool = False, require_chain: bool = False
) -> list[dict]:
    """Validate a stream of events using the first audit schema descriptor in the stream.

    Returns a list of validation errors with event index and missing fields.
    A hash chain is not authentication and, without an external anchor, cannot
    detect arbitrary suffix truncation or a fully rewritten stream.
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
    errors.extend(_validate_hash_chain(event_list, require_chain=require_chain))
    if require_terminal and not any(event.get("type") == "task_finished" for event in event_list):
        errors.append({"index": len(event_list) - 1, "error": "missing task_finished terminal event"})
    return errors
