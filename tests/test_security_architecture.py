from datetime import datetime, timedelta, timezone
from concurrent.futures import ThreadPoolExecutor
import subprocess
import sys
from threading import Barrier

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from iterexa.agent.loop import run_loop
from iterexa.security import ApprovalReplayStore, create_human_approval, approval_matches, scan_patch
from iterexa.verifier.report import VerificationReport


def _reviewer_keypair():
    private_key = Ed25519PrivateKey.generate()
    return private_key, {"security-reviewer": private_key.public_key()}


def test_security_gate_blocks_hard_coded_credentials():
    result = scan_patch("diff --git a/a.py b/a.py\n+API_KEY = 'abcdefgh12345678'")

    assert result["passed"] is False
    assert "SEC-PATCH-002" in result["blocking_rule_ids"]


def test_security_gate_blocks_dynamic_shell_execution():
    result = scan_patch("diff --git a/a.py b/a.py\n+subprocess.run(cmd, shell=True)")

    assert result["passed"] is False
    assert "SEC-PATCH-003" in result["blocking_rule_ids"]


def test_security_gate_ignores_removed_insecure_lines():
    result = scan_patch("diff --git a/a.py b/a.py\n-eval(user_input)\n+safe_function(user_input)")

    assert result["passed"] is True


@pytest.mark.parametrize(
    ("source", "rule_id"),
    [
        ("tempfile.mktemp()", "SEC-PY-001"),
        ("context = ssl._create_unverified_context()", "SEC-PY-002"),
        ("model = torch.load(path, weights_only=False)", "SEC-PY-003"),
        ("value = yaml.load(stream, Loader=yaml.UnsafeLoader)", "SEC-PY-004"),
        ("claims = jwt.decode(token, key, options={'verify_signature': False})", "SEC-PY-005"),
    ],
)
def test_python_security_rules_block_unsafe_added_code(source, rule_id):
    diff = f"diff --git a/src/security.py b/src/security.py\n+++ b/src/security.py\n@@ -1 +1 @@\n+{source}"

    result = scan_patch(diff)

    assert result["passed"] is False
    assert rule_id in result["blocking_rule_ids"]


def test_python_security_rules_are_scoped_to_python_files():
    diff = "diff --git a/docs/example.txt b/docs/example.txt\n+++ b/docs/example.txt\n@@ -1 +1 @@\n+tempfile.mktemp()"

    result = scan_patch(diff)

    assert result["passed"] is True
    assert result["findings"] == []


def test_security_gate_blocks_patch_scope_escape():
    diff = "diff --git a/src/a.py b/src/a.py\n+++ b/src/a.py\n@@ -1 +1 @@\n+safe = True"

    result = scan_patch(diff, allowed_paths=["docs/**"])

    assert result["passed"] is False
    assert "SEC-PATCH-011" in result["blocking_rule_ids"]


def test_security_gate_blocks_deletion_of_forbidden_file():
    diff = "diff --git a/.env b/.env\n--- a/.env\n+++ /dev/null\n@@ -1 +0,0 @@\n-secret=value"

    result = scan_patch(diff, forbidden_paths=[".env"])

    assert result["passed"] is False
    assert "SEC-PATCH-011" in result["blocking_rule_ids"]


@pytest.mark.parametrize(
    "diff",
    [
        "diff --git a/private/data.bin b/private/data.bin\nGIT binary patch\nliteral 0\n",
        "diff --git a/src/data.py b/private/data.py\nsimilarity index 100%\nrename from src/data.py\nrename to private/data.py\n",
        "diff --git a/private/run.sh b/private/run.sh\nold mode 100644\nnew mode 100755\n",
    ],
)
def test_security_gate_checks_scope_of_header_only_changes(diff):
    result = scan_patch(diff, forbidden_paths=["private/**"])
    assert result["passed"] is False
    assert "SEC-PATCH-011" in result["blocking_rule_ids"]


def test_security_gate_rejects_unsupported_quoted_header():
    diff = 'diff --git "a/private/secret.py" "b/private/secret.py"\nold mode 100644\nnew mode 100755\n'
    result = scan_patch(diff, forbidden_paths=["private/**"])
    assert result["passed"] is False
    assert "SEC-PATCH-012" in result["blocking_rule_ids"]


def test_security_gate_empty_allowed_paths_does_not_allow_all():
    result = scan_patch("diff --git a/src/a.py b/src/a.py\n", allowed_paths=[])
    assert result["passed"] is False
    assert "SEC-PATCH-011" in result["blocking_rule_ids"]


@pytest.mark.parametrize(
    ("path", "source", "rule_id"),
    [
        ("src/web.ts", "element.innerHTML = userInput", "SEC-JS-003"),
        ("src/runner.go", 'exec.Command("sh", "-c", input)', "SEC-GO-001"),
        ("src/runner.rs", 'Command::new("sh").arg("-c").arg(input)', "SEC-RS-001"),
    ],
)
def test_language_specific_security_rules_block_unsafe_added_code(path, source, rule_id):
    diff = f"diff --git a/{path} b/{path}\n+++ b/{path}\n@@ -1 +1 @@\n+{source}"

    result = scan_patch(diff)

    assert result["passed"] is False
    assert rule_id in result["blocking_rule_ids"]


def test_external_human_approval_must_match_exact_action():
    action = {"tool": "repo.apply_patch", "arguments": {"path": "src/a.py", "old_text": "a", "new_text": "b"}}
    private_key, public_keys = _reviewer_keypair()
    task_id = "approval-task-match"
    task = {
        "task_id": task_id,
        "human_approval": create_human_approval(
            action, task_id=task_id, reviewer="security-reviewer", private_key=private_key
        ),
    }

    assert approval_matches(task, action, public_keys=public_keys) is True
    assert approval_matches(task, action) is False
    assert approval_matches(
        task, {"tool": "repo.apply_patch", "arguments": {"path": "src/b.py"}}, public_keys=public_keys
    ) is False
    assert approval_matches({**task, "task_id": "different-task"}, action, public_keys=public_keys) is False


def test_external_human_approval_rejects_invalid_signature():
    action = {"tool": "repo.apply_patch", "arguments": {"path": "src/a.py", "new_text": "safe"}}
    private_key, public_keys = _reviewer_keypair()
    task_id = "approval-task-signature"
    task = {
        "task_id": task_id,
        "human_approval": create_human_approval(
            action, task_id=task_id, reviewer="security-reviewer", private_key=private_key
        ),
    }
    task["human_approval"]["signature"] = "invalid-signature"

    assert approval_matches(task, action, public_keys=public_keys) is False


def test_loop_pauses_sensitive_action_without_matching_approval():
    action = {"tool": "repo.apply_patch", "arguments": {"path": "src/a.py", "old_text": "a", "new_text": "b"}}
    task = {
        "task_id": "approval-1",
        "issue_text": "Modify a.py",
        "require_human_approval_actions": ["repo.apply_patch"],
    }

    result = run_loop(
        task,
        model_generate=lambda _: action,
        sandbox_execute=lambda _: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
    )

    assert result["status"] == "paused_for_approval"


def test_loop_fails_closed_without_trusted_approval_secret():
    action = {"tool": "repo.apply_patch", "arguments": {"path": "src/a.py", "old_text": "a", "new_text": "b"}}
    private_key, _ = _reviewer_keypair()
    task = {
        "task_id": "approval-no-server-key",
        "issue_text": "Modify a.py",
        "require_human_approval_actions": ["repo.apply_patch"],
        "human_approval": create_human_approval(
            action,
            task_id="approval-no-server-key",
            reviewer="security-reviewer",
            private_key=private_key,
        ),
    }

    result = run_loop(
        task,
        model_generate=lambda _: action,
        sandbox_execute=lambda _: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
    )

    assert result["status"] == "paused_for_approval"


def test_loop_executes_sensitive_action_with_matching_approval():
    action = {"tool": "repo.apply_patch", "arguments": {"path": "src/a.py", "old_text": "a", "new_text": "b"}}
    private_key, public_keys = _reviewer_keypair()
    task = {
        "task_id": "approval-2",
        "issue_text": "Modify a.py",
        "require_human_approval_actions": ["repo.apply_patch"],
        "human_approval": create_human_approval(
            action, task_id="approval-2", reviewer="security-reviewer", private_key=private_key
        ),
    }

    actions = iter([action, {"tool": "task.finish", "arguments": {}}])
    result = run_loop(
        task,
        model_generate=lambda _: next(actions),
        sandbox_execute=lambda _: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        approval_public_keys=public_keys,
    )

    assert result["status"] == "accepted"


def test_loop_rejects_reuse_of_approval_signature():
    action = {"tool": "repo.apply_patch", "arguments": {"path": "src/a.py", "old_text": "a", "new_text": "b"}}
    private_key, public_keys = _reviewer_keypair()
    task = {
        "task_id": "approval-replay",
        "issue_text": "Modify a.py",
        "require_human_approval_actions": ["repo.apply_patch"],
        "human_approval": create_human_approval(
            action, task_id="approval-replay", reviewer="security-reviewer", private_key=private_key
        ),
    }
    actions = iter([action, action])
    executed = []
    events = []

    result = run_loop(
        task,
        model_generate=lambda _: next(actions),
        sandbox_execute=lambda proposal: executed.append(proposal) or {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
        emit_event=events.append,
        approval_public_keys=public_keys,
    )

    required = [event for event in events if event["type"] == "approval_required"]
    assert result["status"] == "paused_for_approval"
    assert len(executed) == 1
    assert required[-1]["reason"] == "approval_replayed"


def test_approval_replay_store_survives_new_instance(tmp_path):
    store_path = tmp_path / "approvals.json"
    first = ApprovalReplayStore(store_path)
    entry = {
        "signature": "signature-1",
        "task_id": "task-1",
        "action_fingerprint": "fingerprint-1",
        "expires_at": "2026-12-29T00:10:00+00:00",
    }

    assert first.consume(**entry, now=datetime(2026, 12, 29, tzinfo=timezone.utc)) is True
    assert ApprovalReplayStore(store_path).consume(
        **entry, now=datetime(2026, 12, 29, 0, 1, tzinfo=timezone.utc)
    ) is False


def test_approval_replay_store_is_atomic_across_independent_instances(tmp_path):
    store_path = tmp_path / "approvals.sqlite3"
    barrier = Barrier(8)

    def consume_once(_):
        store = ApprovalReplayStore(store_path)
        barrier.wait()
        return store.consume(
            signature="same-signature",
            task_id="task-1",
            action_fingerprint="fingerprint-1",
            expires_at="2099-01-01T00:00:00+00:00",
        )

    with ThreadPoolExecutor(max_workers=8) as executor:
        results = list(executor.map(consume_once, range(8)))
    assert results.count(True) == 1
    assert results.count(False) == 7


def test_approval_replay_store_is_atomic_across_processes(tmp_path):
    script = (
        "import sys\n"
        "from iterexa.security import ApprovalReplayStore\n"
        "sys.stdin.readline()\n"
        "result = ApprovalReplayStore(sys.argv[1]).consume(\n"
        "    signature='same-signature', task_id='task-1', action_fingerprint='fingerprint-1',\n"
        "    expires_at='2099-01-01T00:00:00+00:00')\n"
        "print(int(result))\n"
    )
    workers = [
        subprocess.Popen(
            [sys.executable, "-c", script, str(tmp_path / "approvals.sqlite3")],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        for _ in range(4)
    ]
    try:
        for worker in workers:
            worker.stdin.write("start\n")
            worker.stdin.flush()
        outputs = [worker.communicate(timeout=30) for worker in workers]
        assert all(worker.returncode == 0 for worker in workers), outputs
        assert sorted(stdout.strip() for stdout, _ in outputs) == ["0", "0", "0", "1"]
    finally:
        for worker in workers:
            if worker.poll() is None:
                worker.kill()
                worker.wait()


@pytest.mark.parametrize("contents", [b"{broken json", b'{}', b'[]', b'garbage'])
def test_approval_replay_store_rejects_existing_invalid_state(tmp_path, contents):
    store_path = tmp_path / "approvals.json"
    store_path.write_bytes(contents)
    assert not ApprovalReplayStore(store_path).consume(
        signature="signature-1",
        task_id="task-1",
        action_fingerprint="fingerprint-1",
        expires_at="2099-01-01T00:00:00+00:00",
    )
    assert store_path.read_bytes() == contents


def test_approval_replay_store_rejects_expired_or_invalid_expiry(tmp_path):
    store = ApprovalReplayStore(tmp_path / "approvals.sqlite3")
    for expiry in ("invalid", "2026-12-29T00:00:00", "2026-12-29T00:00:00+00:00"):
        assert not store.consume(
            signature="signature-1",
            task_id="task-1",
            action_fingerprint="fingerprint-1",
            expires_at=expiry,
            now=datetime(2026, 12, 29, tzinfo=timezone.utc),
        )


def test_human_approval_rejects_excessive_ttl():
    private_key, _ = _reviewer_keypair()
    with pytest.raises(ValueError, match="ttl_seconds"):
        create_human_approval(
            {"tool": "repo.apply_patch", "arguments": {}},
            task_id="short-key-task",
            reviewer="security-reviewer",
            private_key=private_key,
            ttl_seconds=601,
        )


def test_human_approval_expires_and_unknown_signer_is_rejected():
    private_key, public_keys = _reviewer_keypair()
    task_id = "approval-expiry"
    issued = datetime(2026, 12, 29, tzinfo=timezone.utc)
    action = {"tool": "repo.apply_patch", "arguments": {"path": "src/a.py"}}
    task = {
        "task_id": task_id,
        "human_approval": create_human_approval(
            action,
            task_id=task_id,
            reviewer="security-reviewer",
            private_key=private_key,
            ttl_seconds=60,
            now=issued,
        ),
    }

    assert approval_matches(task, action, public_keys=public_keys, now=issued + timedelta(seconds=30)) is True
    assert approval_matches(task, action, public_keys=public_keys, now=issued + timedelta(seconds=61)) is False
    assert approval_matches(task, action, public_keys={}) is False


def test_loop_rejects_finish_when_security_gate_fails():
    task = {"task_id": "security-1", "issue_text": "Fix parser", "max_steps": 2}

    result = run_loop(
        task,
        model_generate=lambda _: {"tool": "task.finish", "arguments": {}},
        sandbox_execute=lambda _: {"status": "ok"},
        verify=lambda: VerificationReport(
            accepted=True,
            patch_valid=True,
            security_passed=False,
            security_blocking_rule_ids=("SEC-PATCH-002",),
        ),
    )

    assert result["status"] == "budget_exhausted"
    assert any("security_passed" in failure for failure in result["state"].failures)


@pytest.mark.parametrize(
    ("diff", "rule_id"),
    [
        ("+cursor.execute('SELECT * FROM users WHERE name=' + name)", "SEC-PATCH-007"),
        ("+requests.get(url, verify=False)", "SEC-PATCH-008"),
        ("+digest = hashlib.md5(payload).hexdigest()", "SEC-PATCH-009"),
        ("+app.run(debug=True)", "SEC-PATCH-010"),
    ],
)
def test_security_gate_blocks_additional_dangerous_patterns(diff, rule_id):
    result = scan_patch("diff --git a/a.py b/a.py\n" + diff)

    assert result["passed"] is False
    assert rule_id in result["blocking_rule_ids"]
