import json

import pytest

import iterexa.cli as cli
from iterexa.observability.audit import JsonlAuditLogger
from iterexa.observability.schema import build_audit_schema_descriptor
from iterexa.observability.validator import validate_event_stream


def test_audit_logger_writes_hash_linked_events(tmp_path):
    path = tmp_path / "audit.jsonl"
    logger = JsonlAuditLogger(str(path))
    logger.emit({"type": "audit_schema_descriptor"})
    logger.emit({"type": "task_started", "task_id": "task-1"})

    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    assert events[0]["previous_hash"] == "0" * 64
    assert events[1]["previous_hash"] == events[0]["event_hash"]
    assert validate_event_stream(events) == []


def test_audit_validator_detects_tampering(tmp_path):
    path = tmp_path / "audit.jsonl"
    logger = JsonlAuditLogger(str(path))
    logger.emit({"type": "audit_schema_descriptor"})
    logger.emit({"type": "task_started", "task_id": "task-1"})
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    events[1]["task_id"] = "tampered"

    errors = validate_event_stream(events)

    assert any(error["error"] == "audit event hash mismatch" for error in errors)


def test_strict_audit_validator_detects_truncated_tail(tmp_path):
    """A missing expected terminal event is detectable, not arbitrary truncation."""
    path = tmp_path / "audit.jsonl"
    logger = JsonlAuditLogger(str(path))
    logger.emit({"type": "audit_schema_descriptor"})
    logger.emit({"type": "task_started", "task_id": "task-1"})

    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    errors = validate_event_stream(events, require_terminal=True)

    assert any(error["error"] == "missing task_finished terminal event" for error in errors)


@pytest.mark.parametrize("index", [0, 1, 2])
@pytest.mark.parametrize("fields", [("previous_hash",), ("event_hash",), ("previous_hash", "event_hash")])
def test_rejects_stripped_chain_fields_at_any_position(tmp_path, index, fields):
    path = tmp_path / "audit.jsonl"
    logger = JsonlAuditLogger(str(path))
    for event in (build_audit_schema_descriptor(), {"type": "task_started", "task_id": "t1"},
                  {"type": "task_finished", "task_id": "t1"}):
        logger.emit(event)
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    for field in fields:
        del events[index][field]

    errors = validate_event_stream(events)

    assert any(error.get("index") == index and error.get("error") == "audit chain fields missing or invalid"
               for error in errors)


@pytest.mark.parametrize("field", ["previous_hash", "event_hash"])
def test_rejects_null_chain_fields(tmp_path, field):
    path = tmp_path / "audit.jsonl"
    logger = JsonlAuditLogger(str(path))
    logger.emit(build_audit_schema_descriptor())
    events = [json.loads(path.read_text(encoding="utf-8"))]
    events[0][field] = None

    assert validate_event_stream(events)[0]["error"] == "audit chain fields missing or invalid"


def test_legacy_stream_is_accepted_by_default_but_rejected_when_chain_required():
    events = [build_audit_schema_descriptor(),
              {"type": "task_finished", "task_id": "t1", "audit_schema_version": 1}]

    assert validate_event_stream(events, require_terminal=True) == []
    assert len(validate_event_stream(events, require_terminal=True, require_chain=True)) == 2


def test_cli_strict_validation_rejects_legacy_stream(tmp_path, capsys):
    path = tmp_path / "legacy.jsonl"
    events = [build_audit_schema_descriptor(),
              {"type": "task_finished", "task_id": "t1", "audit_schema_version": 1}]
    path.write_text("\n".join(json.dumps(event) for event in events) + "\n", encoding="utf-8")

    assert cli.main(["--validate-audit-log", str(path)]) == 0
    assert json.loads(capsys.readouterr().out)["status"] == "audit_valid"
    assert cli.main(["--validate-audit-log", str(path), "--strict-audit"]) == 3
    assert json.loads(capsys.readouterr().out)["status"] == "audit_invalid"


def test_cli_strict_task_validation_rejects_unchained_events(tmp_path, capsys, monkeypatch):
    task_path = tmp_path / "task.json"
    task_path.write_text(json.dumps({
        "task_id": "t1", "issue_text": "Smoke task",
        "repository_url": "https://github.com/example/project.git", "base_commit": "abc123",
        "acceptance_commands": ["pytest -q"], "max_steps": 2,
    }), encoding="utf-8")
    audit_path = tmp_path / "audit.jsonl"

    def unchained_emit(self, event):
        payload = dict(event)
        payload.setdefault("audit_schema_version", self.AUDIT_SCHEMA_VERSION)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload) + "\n")

    monkeypatch.setattr(cli.JsonlAuditLogger, "emit", unchained_emit)
    code = cli.main([
        "--task", str(task_path), "--repo", str(tmp_path), "--audit-log", str(audit_path),
        "--trajectory-root", str(tmp_path / "traces"), "--strict-audit", "--smoke-verify",
    ])

    result = json.loads(capsys.readouterr().out)
    assert code == 5
    assert any(error.get("error") == "audit chain fields missing or invalid"
               for error in result["audit_validation"]["errors"])


def test_append_resumes_valid_chain_and_ignores_supplied_hash(tmp_path):
    path = tmp_path / "audit.jsonl"
    logger = JsonlAuditLogger(str(path))
    logger.emit(build_audit_schema_descriptor())
    previous = json.loads(path.read_text(encoding="utf-8"))["event_hash"]

    JsonlAuditLogger(str(path)).emit({"type": "task_finished", "task_id": "t1", "event_hash": "caller"})
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    assert events[1]["previous_hash"] == previous
    assert validate_event_stream(events, require_chain=True, require_terminal=True) == []


@pytest.mark.parametrize("corruption", ["json", "non_object", "missing_fields", "tampered", "no_newline", "earlier"])
def test_append_rejects_corrupted_existing_log_without_modifying_it(tmp_path, corruption):
    path = tmp_path / "audit.jsonl"
    logger = JsonlAuditLogger(str(path))
    logger.emit(build_audit_schema_descriptor())
    logger.emit({"type": "task_finished", "task_id": "t1"})
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    if corruption == "json":
        text = path.read_text(encoding="utf-8") + '{"partial":\n'
    elif corruption == "non_object":
        text = path.read_text(encoding="utf-8") + '[]\n'
    elif corruption == "no_newline":
        text = path.read_text(encoding="utf-8").rstrip("\n")
    else:
        if corruption == "missing_fields":
            del events[-1]["event_hash"]
        elif corruption == "tampered":
            events[-1]["task_id"] = "changed"
        else:
            events[0]["type"] = "changed"
        text = "".join(json.dumps(event) + "\n" for event in events)
    path.write_text(text, encoding="utf-8")
    original = path.read_bytes()

    with pytest.raises(ValueError):
        JsonlAuditLogger(str(path))

    assert path.read_bytes() == original


def test_append_rejects_legacy_log(tmp_path):
    path = tmp_path / "legacy.jsonl"
    path.write_text(json.dumps(build_audit_schema_descriptor()) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="invalid audit hash chain"):
        JsonlAuditLogger(str(path))


def test_write_failure_prevents_reusing_logger(tmp_path):
    path = tmp_path / "audit.jsonl"
    logger = JsonlAuditLogger(str(path))
    path.mkdir()
    with pytest.raises(OSError):
        logger.emit({"type": "task_started"})
    path.rmdir()

    with pytest.raises(RuntimeError, match="write previously failed"):
        logger.emit({"type": "task_started"})
    assert not path.exists()


def test_valid_chained_prefix_does_not_prove_complete_or_authentic_history(tmp_path):
    """Even a terminal-bearing prefix validates; an unkeyed chain needs an external anchor."""
    path = tmp_path / "audit.jsonl"
    logger = JsonlAuditLogger(str(path))
    logger.emit(build_audit_schema_descriptor())
    logger.emit({"type": "task_finished", "task_id": "t1"})
    logger.emit({"type": "task_started", "task_id": "t2"})
    events = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    assert validate_event_stream(events[:-1], require_chain=True, require_terminal=True) == []
