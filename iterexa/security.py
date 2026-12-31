"""Independent deterministic checks for candidate patches and human approvals."""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import base64
import binascii
import json
import os
import re
import fnmatch
import sqlite3
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey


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

# These checks are intentionally conservative and limited to Python source files.
# They complement, but do not replace, a maintained static-analysis scanner.
_PYTHON_PATTERNS = (
    ("SEC-PY-001", "high", re.compile(r"\btempfile\.mktemp\s*\("), "insecure temporary-file name generation detected"),
    ("SEC-PY-002", "high", re.compile(r"\bssl\._create_unverified_context\s*\("), "TLS verification disabled through an unverified SSL context"),
    ("SEC-PY-003", "high", re.compile(r"\btorch\.load\s*\([^\n)]{0,200}?\bweights_only\s*=\s*False\b"), "PyTorch checkpoint loading permits unsafe object deserialization"),
    ("SEC-PY-004", "high", re.compile(r"\byaml\.load\s*\([^\n)]{0,160}?\bLoader\s*=\s*(?:yaml\.)?(?:Loader|UnsafeLoader)\b"), "unsafe YAML loader selected explicitly"),
    ("SEC-PY-005", "high", re.compile(r"\bjwt\.decode\s*\([^\n)]{0,200}?verify_signature[\"']?\s*:\s*False\b"), "JWT signature verification disabled"),
)

_LANGUAGE_PATTERNS = {
    (".js", ".jsx", ".ts", ".tsx"): (
        ("SEC-JS-001", "high", re.compile(r"\beval\s*\(|\bnew\s+Function\s*\("), "dynamic JavaScript execution detected"),
        ("SEC-JS-002", "high", re.compile(r"\b(?:child_process\.)?(?:exec|execSync|spawn)\s*\("), "shell-capable Node.js process execution detected"),
        ("SEC-JS-003", "high", re.compile(r"\.(?:innerHTML|outerHTML)\s*="), "unsafe HTML assignment detected"),
    ),
    (".go",): (
        ("SEC-GO-001", "high", re.compile(r"\bexec\.Command(?:Context)?\s*\([^\n]*[\"'](?:sh|bash|cmd)[\"'][^\n]*[\"']-c[\"']"), "shell command execution detected"),
        ("SEC-GO-002", "high", re.compile(r"\b(?:md5|sha1)\.(?:New|Sum)\s*\("), "weak cryptographic digest detected"),
    ),
    (".rs",): (
        ("SEC-RS-001", "high", re.compile(r"\bCommand::new\s*\([\"'](?:sh|bash|cmd)[\"']\)[^\n]*\.arg\s*\([\"']-c[\"']\)"), "shell command execution detected"),
        ("SEC-RS-002", "high", re.compile(r"\b(?:md5|sha1)::", re.IGNORECASE), "weak cryptographic digest detected"),
    ),
}


def _git_diff_paths(header: str) -> tuple[str, str] | None:
    """Return both Git header paths, rejecting unsupported or ambiguous quoting."""
    payload = header.removeprefix("diff --git ")
    if payload.startswith('"'):
        # Git uses C-style quoting, including octal bytes; unsupported forms
        # must block acceptance rather than be mistaken for an allowed path.
        return None
    if not payload.startswith("a/"):
        return None
    separators = [match.start() for match in re.finditer(r" b/", payload)]
    if len(separators) != 1:
        return None
    offset = separators[0]
    source, destination = payload[2:offset], payload[offset + 3:]
    if not source or not destination or source.startswith('"') or destination.startswith('"'):
        return None
    return source, destination


def scan_patch(
    unified_diff: str,
    *,
    allowed_paths: list[str] | None = None,
    forbidden_paths: list[str] | None = None,
) -> dict:
    """Scan only added lines in a unified diff and return structured findings."""
    added_lines: list[str] = []
    python_added_lines: list[str] = []
    language_added_lines: dict[str, list[str]] = {}
    current_path: str | None = None
    changed_paths: set[str] = set()
    invalid_header = False
    for line in unified_diff.splitlines():
        if line.startswith("diff --git "):
            paths = _git_diff_paths(line)
            if paths is None:
                invalid_header = True
                current_path = None
            else:
                changed_paths.update(paths)
                current_path = paths[1]
        elif line.startswith("+++ "):
            current_path = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("+") and not line.startswith("+++"):
            added_line = line[1:]
            added_lines.append(added_line)
            if current_path and current_path.lower().endswith(".py"):
                python_added_lines.append(added_line)
            if current_path:
                suffix = Path(current_path.lower()).suffix
                language_added_lines.setdefault(suffix, []).append(added_line)

    findings: list[SecurityFinding] = []
    added_text = "\n".join(added_lines)
    for rule_id, severity, pattern, message in _PATTERNS:
        if pattern.search(added_text):
            findings.append(SecurityFinding(rule_id=rule_id, severity=severity, message=message))

    python_text = "\n".join(python_added_lines)
    for rule_id, severity, pattern, message in _PYTHON_PATTERNS:
        if python_text and pattern.search(python_text):
            findings.append(SecurityFinding(rule_id=rule_id, severity=severity, message=message))

    for suffixes, patterns in _LANGUAGE_PATTERNS.items():
        language_text = "\n".join(
            line for suffix, lines in language_added_lines.items() if suffix in suffixes for line in lines
        )
        for rule_id, severity, pattern, message in patterns:
            if language_text and pattern.search(language_text):
                findings.append(SecurityFinding(rule_id=rule_id, severity=severity, message=message))

    changed_paths.update(
        line[6:]
        for line in unified_diff.splitlines()
        if line.startswith(("--- a/", "+++ b/"))
    )
    allowed = ["**"] if allowed_paths is None else allowed_paths
    forbidden = forbidden_paths or []
    out_of_scope = sorted(
        path
        for path in changed_paths
        if path != "/dev/null"
        and (
            any(path.startswith(pattern.removesuffix("/**")) for pattern in forbidden)
            or ("**" not in allowed and not any(fnmatch.fnmatch(path, pattern) for pattern in allowed))
        )
    )
    if out_of_scope:
        findings.append(
            SecurityFinding(
                rule_id="SEC-PATCH-011",
                severity="high",
                message="patch changes files outside the task path policy: " + ", ".join(out_of_scope),
            )
        )
    if invalid_header:
        findings.append(
            SecurityFinding(
                rule_id="SEC-PATCH-012",
                severity="high",
                message="patch contains an unsupported or ambiguous Git diff header",
            )
        )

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


_APPROVAL_MAX_LIFETIME = timedelta(minutes=10)


class ApprovalReplayStore:
    """Persist consumed approvals in a transactional, single-host SQLite ledger.

    Existing JSON ledgers are intentionally not migrated automatically: silently
    dropping their entries would allow previously consumed approvals to replay.
    """

    def __init__(self, path: str | os.PathLike[str]):
        self.path = Path(path)

    def consume(
        self,
        *,
        signature: str,
        task_id: str,
        action_fingerprint: str,
        expires_at: str,
        now: datetime | None = None,
    ) -> bool:
        """Consume once across processes; unavailable or invalid state fails closed."""
        if not signature or not task_id or not action_fingerprint:
            return False
        try:
            expiry = datetime.fromisoformat(expires_at)
            current = now or datetime.now(timezone.utc)
            if expiry.tzinfo is None or current.tzinfo is None or expiry <= current:
                return False
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(str(self.path), timeout=5) as connection:
                # The write lock covers table creation and insertion across workers.
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    "CREATE TABLE IF NOT EXISTS consumed_approvals "
                    "(signature TEXT PRIMARY KEY, task_id TEXT NOT NULL, "
                    "action_fingerprint TEXT NOT NULL, expires_at TEXT NOT NULL)"
                )
                cursor = connection.execute(
                    "INSERT OR IGNORE INTO consumed_approvals VALUES (?, ?, ?, ?)",
                    (signature, task_id, action_fingerprint, expires_at),
                )
                return cursor.rowcount == 1
        except (OSError, sqlite3.Error, TypeError, ValueError):
            return False


def _approval_payload(*, task_id: str, reviewer: str, fingerprint: str, issued_at: str, expires_at: str) -> bytes:
    return json.dumps(
        {
            "status": "approved",
            "task_id": task_id,
            "reviewer": reviewer,
            "action_fingerprint": fingerprint,
            "issued_at": issued_at,
            "expires_at": expires_at,
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode("utf-8")


def load_approval_public_keys(encoded: str | None = None) -> dict[str, Ed25519PublicKey]:
    """Load trusted reviewer keys from a reviewer-name to base64-key JSON mapping."""
    raw = encoded if encoded is not None else os.getenv("ITEREXA_APPROVAL_PUBLIC_KEYS", "")
    if not raw:
        return {}
    try:
        key_map = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError("ITEREXA_APPROVAL_PUBLIC_KEYS must be a JSON object") from exc
    if not isinstance(key_map, dict):
        raise ValueError("ITEREXA_APPROVAL_PUBLIC_KEYS must be a JSON object")

    public_keys: dict[str, Ed25519PublicKey] = {}
    try:
        for reviewer, encoded_key in key_map.items():
            if not isinstance(reviewer, str) or not reviewer.strip() or not isinstance(encoded_key, str):
                raise ValueError
            public_keys[reviewer.strip()] = Ed25519PublicKey.from_public_bytes(
                base64.b64decode(encoded_key, validate=True)
            )
    except (ValueError, binascii.Error) as exc:
        raise ValueError("approval public keys must map reviewer names to base64 Ed25519 public keys") from exc
    return public_keys


def approval_matches(
    task: dict,
    action: dict,
    *,
    public_keys: dict[str, Ed25519PublicKey] | None = None,
    now: datetime | None = None,
) -> bool:
    """Validate an action approval using the reviewer's trusted public key."""
    record = task.get("human_approval")
    task_id = task.get("task_id")
    if (
        not isinstance(record, dict)
        or not isinstance(task_id, str)
        or not task_id
        or record.get("task_id") != task_id
        or record.get("status") != "approved"
        or record.get("algorithm") != "Ed25519"
    ):
        return False

    reviewer = record.get("reviewer")
    signature = record.get("signature")
    issued_at = record.get("issued_at")
    expires_at = record.get("expires_at")
    if not isinstance(reviewer, str) or not reviewer.strip() or not isinstance(signature, str):
        return False
    public_key = (public_keys or {}).get(reviewer.strip())
    if not isinstance(public_key, Ed25519PublicKey):
        return False

    try:
        issued = datetime.fromisoformat(issued_at)
        expires = datetime.fromisoformat(expires_at)
        if issued.tzinfo is None or expires.tzinfo is None:
            return False
        issued = issued.astimezone(timezone.utc)
        expires = expires.astimezone(timezone.utc)
        current = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
        if issued > current or expires <= current or expires <= issued or expires - issued > _APPROVAL_MAX_LIFETIME:
            return False
        fingerprint = action_fingerprint(action)
        if record.get("action_fingerprint") != fingerprint:
            return False
        public_key.verify(
            base64.b64decode(signature, validate=True),
            _approval_payload(
                task_id=task_id,
                reviewer=reviewer.strip(),
                fingerprint=fingerprint,
                issued_at=issued_at,
                expires_at=expires_at,
            ),
        )
    except (InvalidSignature, TypeError, ValueError, binascii.Error):
        return False
    return True


def create_human_approval(
    action: dict,
    *,
    task_id: str,
    reviewer: str,
    private_key: Ed25519PrivateKey,
    ttl_seconds: int = 300,
    now: datetime | None = None,
) -> dict:
    """Create a short-lived approval signed by the reviewer's private key."""
    if not task_id.strip() or not reviewer.strip():
        raise ValueError("approval task_id and reviewer are required")
    if not isinstance(private_key, Ed25519PrivateKey):
        raise ValueError("approval private_key must be an Ed25519 private key")
    if not 1 <= ttl_seconds <= int(_APPROVAL_MAX_LIFETIME.total_seconds()):
        raise ValueError("approval ttl_seconds must be between 1 and 600")

    fingerprint = action_fingerprint(action)
    issued = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    expires = issued + timedelta(seconds=ttl_seconds)
    issued_at = issued.isoformat(timespec="seconds")
    expires_at = expires.isoformat(timespec="seconds")
    payload = _approval_payload(
        task_id=task_id.strip(),
        reviewer=reviewer.strip(),
        fingerprint=fingerprint,
        issued_at=issued_at,
        expires_at=expires_at,
    )
    return {
        "status": "approved",
        "algorithm": "Ed25519",
        "task_id": task_id.strip(),
        "reviewer": reviewer.strip(),
        "action_fingerprint": fingerprint,
        "issued_at": issued_at,
        "expires_at": expires_at,
        "signature": base64.b64encode(private_key.sign(payload)).decode("ascii"),
    }
