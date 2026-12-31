"""File-backed security finding triage records."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re
from threading import Lock


_STATUSES = {"open", "triaged", "remediated", "disclosed"}
_STATUS_ORDER = {"open": 0, "triaged": 1, "remediated": 2, "disclosed": 3}
_SEVERITIES = {"low", "medium", "high", "critical"}
_IDENTIFIER = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,127}$")


class SecurityTriageLedger:
    """Persist finding lifecycle records without storing secrets or patch contents."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._lock = Lock()

    def record(
        self,
        *,
        finding_id: str,
        rule_id: str,
        severity: str,
        title: str,
        regression_test: str | None = None,
        remediation_reference: str | None = None,
        discovered_at: str | None = None,
    ) -> dict:
        self._validate_identifier(finding_id, "finding_id")
        self._validate_identifier(rule_id, "rule_id")
        if severity not in _SEVERITIES:
            raise ValueError("severity must be low, medium, high, or critical")
        if not isinstance(title, str) or not title.strip():
            raise ValueError("title is required")
        with self._lock:
            records = self._read()
            if finding_id in records:
                raise ValueError("finding_id already exists")
            record = {
                "finding_id": finding_id,
                "rule_id": rule_id,
                "severity": severity,
                "title": title.strip(),
                "status": "open",
                "discovered_at": discovered_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "regression_test": regression_test,
                "remediation_reference": remediation_reference,
            }
            records[finding_id] = record
            self._write(records)
            return dict(record)

    def transition(self, finding_id: str, status: str, *, reference: str | None = None) -> dict:
        if status not in _STATUSES:
            raise ValueError("status must be open, triaged, remediated, or disclosed")
        with self._lock:
            records = self._read()
            if finding_id not in records:
                raise KeyError(f"finding not found: {finding_id}")
            record = dict(records[finding_id])
            if _STATUS_ORDER[status] < _STATUS_ORDER.get(record.get("status"), -1):
                raise ValueError("security finding status cannot move backwards")
            record["status"] = status
            if reference is not None:
                record["status_reference"] = reference
            record["updated_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            records[finding_id] = record
            self._write(records)
            return record

    def get(self, finding_id: str) -> dict | None:
        with self._lock:
            record = self._read().get(finding_id)
            return dict(record) if isinstance(record, dict) else None

    def _read(self) -> dict:
        try:
            value = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return {}
        except (OSError, UnicodeError, json.JSONDecodeError) as exc:
            raise ValueError("security triage ledger is unreadable or corrupt") from exc
        if not isinstance(value, dict) or any(not isinstance(record, dict) for record in value.values()):
            raise ValueError("security triage ledger is unreadable or corrupt")
        return value

    def _write(self, records: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(f".{self.path.name}.tmp")
        temporary.write_text(json.dumps(records, indent=2, sort_keys=True), encoding="utf-8")
        temporary.replace(self.path)

    @staticmethod
    def _validate_identifier(value: str, name: str) -> None:
        if not isinstance(value, str) or not _IDENTIFIER.fullmatch(value):
            raise ValueError(f"{name} must be a safe identifier")
