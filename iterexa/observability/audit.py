import json
from pathlib import Path


class JsonlAuditLogger:
    """Append-only JSONL audit sink for structured runtime events."""

    AUDIT_SCHEMA_VERSION = 1

    def __init__(self, path: str):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def emit(self, event: dict) -> None:
        payload = dict(event)
        payload.setdefault("audit_schema_version", self.AUDIT_SCHEMA_VERSION)
        with self.path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=True))
            handle.write("\n")
