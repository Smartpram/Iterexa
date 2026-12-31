import json
from hashlib import sha256
from pathlib import Path

from iterexa.observability.schema import AUDIT_SCHEMA_VERSION as CURRENT_AUDIT_SCHEMA_VERSION
from iterexa.observability.validator import _validate_hash_chain


class JsonlAuditLogger:
    """Append-only single-writer sink; unkeyed hashes do not authenticate events."""

    AUDIT_SCHEMA_VERSION = CURRENT_AUDIT_SCHEMA_VERSION

    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._previous_hash = self._last_hash()
        self._write_failed = False

    def emit(self, event: dict) -> None:
        if self._write_failed:
            raise RuntimeError("audit log write previously failed; reopen and validate the log")
        payload = dict(event)
        payload.setdefault("audit_schema_version", self.AUDIT_SCHEMA_VERSION)
        payload["previous_hash"] = self._previous_hash
        payload.pop("event_hash", None)
        payload["event_hash"] = self._hash_event(payload)
        try:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(payload, ensure_ascii=True))
                handle.write("\n")
        except (OSError, ValueError, TypeError):
            self._write_failed = True
            raise
        self._previous_hash = payload["event_hash"]

    @staticmethod
    def _hash_event(event: dict) -> str:
        canonical = json.dumps(event, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        return sha256(canonical.encode("utf-8")).hexdigest()

    def _last_hash(self) -> str:
        try:
            text = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return "0" * 64
        if not text:
            return "0" * 64
        if not text.endswith("\n"):
            raise ValueError("cannot append to audit log without a final newline")
        try:
            events = [json.loads(line) for line in text.splitlines()]
        except json.JSONDecodeError as exc:
            raise ValueError("cannot append to invalid audit JSONL") from exc
        if not all(isinstance(event, dict) for event in events):
            raise ValueError("cannot append to audit log containing non-object events")
        errors = _validate_hash_chain(events, require_chain=True)
        if errors:
            raise ValueError(f"cannot append to invalid audit hash chain: {errors[0]}")
        return events[-1]["event_hash"]
