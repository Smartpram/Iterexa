"""Independent deterministic checks for candidate patches and human approvals."""

from dataclasses import asdict, dataclass
from hashlib import sha256
import hmac
import json
import re


@dataclass(frozen=True)
class SecurityFinding:
    rule_id: str
    severity: str
    message: str


_PATTERNS = (
    ("SEC-PATCH-001", "critical", re.compile(r"(?i)-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"), "private key material detected"),
    ("SEC-PATCH-002", "high", re.compile(r"(?i)(?:api[_-]?key|secret|password|token|client_secret)\s*[:=]\s*[\"'][^\"']{8,}[\"']"), "hard-coded credential detected"),
    ("SEC-PATCH-003", "high", re.compile(r"(?i)(?:subprocess\.run|os\.system|Popen)\s*\([^\n]*shell\s*=\s*True"), "shell execution with shell=True detected"),
    ("SEC-PATCH-004", "high", re.compile(r"(?i)(?:eval\s*\(|exec\s*\(|pickle\.loads\s*\(|yaml\.load\s*\([^,)]*\))"), "potentially unsafe dynamic execution detected"),
    ("SEC-PATCH-005", "high", re.compile(r"(?i)(?:extra-index-url|--index-url)\s+https?://[^\s]+"), "unapproved dependency index detected"),
    ("SEC-PATCH-006", "medium", re.compile(r"(?i)(?:curl\s+[^\n]*\s*\|\s*(?:ba)?sh|wget\s+[^\n]*\s*\|\s*(?:ba)?sh)"), "remote script piping to a shell detected"),
    ("SEC-PATCH-007", "high", re.compile(r"(?i)(?:cursor\.execute|execute\s*)\s*\([^\n]*(?:\+|\.format\s*\(|f[\"'])"), "potential SQL injection through dynamic query construction detected"),
    ("SEC-PATCH-008", "high", re.compile(r"(?i)(?:verify\s*=\s*False|NODE_TLS_REJECT_UNAUTHORIZED\s*=\s*[\"']?0)"), "TLS certificate verification disabled detected"),
    ("SEC-PATCH-009", "high", re.compile(r"(?i)(?:md5\s*\(|sha1\s*\(|hashlib\.md5\b|hashlib\.sha1\b)"), "weak cryptographic digest detected"),
    ("SEC-PATCH-010", "high", re.compile(r"(?i)(?:debug\s*=\s*True|app\.run\([^\n]*debug)"), "debug mode enabled in generated application code detected"),
)


def scan_patch(unified_diff: str) -> dict:
    """Scan only added lines in a unified diff and return structured findings."""
    added_lines = "\n".join(
        line[1:] for line in unified_diff.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    )

    findings: list[SecurityFinding] = []
    for rule_id, severity, pattern, message in _PATTERNS:
        if pattern.search(added_lines):
            findings.append(SecurityFinding(rule_id=rule_id, severity=severity, message=message))

    blocking = sorted({finding.rule_id for finding in findings if finding.severity in {"critical", "high"}})
    return {
        "passed": not blocking,
        "blocking_rule_ids": blocking,
        "findings": [asdict(finding) for finding in findings],
    }


def action_fingerprint(action: dict) -> str:
    """Return a stable fingerprint for an exact structured action."""
    canonical = json.dumps(action, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return sha256(canonical.encode("utf-8")).hexdigest()


def approval_matches(task: dict, action: dict) -> bool:
    """Validate an authenticated human approval against the exact action."""
    record = task.get("human_approval")
    secret = task.get("human_approval_secret")
    if not isinstance(record, dict) or not isinstance(secret, str) or not secret:
        return False
    if record.get("status") != "approved":
        return False
    reviewer = record.get("reviewer")
    signature = record.get("signature")
    if not isinstance(reviewer, str) or not reviewer.strip():
        return False
    if not isinstance(signature, str):
        return False

    fingerprint = action_fingerprint(action)
    payload = f"approved|{reviewer.strip()}|{fingerprint}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), payload, sha256).hexdigest()
    return (
        hmac.compare_digest(signature, expected)
        and record.get("action_fingerprint") == fingerprint
    )


def create_human_approval(action: dict, *, reviewer: str, secret: str) -> dict:
    """Create an approval record authenticated against the exact action."""
    if not reviewer.strip() or not secret:
        raise ValueError("approval reviewer and secret are required")
    fingerprint = action_fingerprint(action)
    payload = f"approved|{reviewer.strip()}|{fingerprint}".encode("utf-8")
    signature = hmac.new(secret.encode("utf-8"), payload, sha256).hexdigest()
    return {
        "status": "approved",
        "reviewer": reviewer.strip(),
        "action_fingerprint": fingerprint,
        "signature": signature,
    }
