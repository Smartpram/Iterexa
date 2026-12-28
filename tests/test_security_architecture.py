import pytest

from iterexa.agent.loop import run_loop
from iterexa.security import create_human_approval, approval_matches, scan_patch
from iterexa.verifier.report import VerificationReport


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


def test_external_human_approval_must_match_exact_action():
    action = {"tool": "repo.apply_patch", "arguments": {"path": "src/a.py", "old_text": "a", "new_text": "b"}}
    secret = "test-review-secret"
    task = {
        "human_approval_secret": secret,
        "human_approval": create_human_approval(action, reviewer="security-reviewer", secret=secret),
    }

    assert approval_matches(task, action) is True
    assert approval_matches(task, {"tool": "repo.apply_patch", "arguments": {"path": "src/b.py"}}) is False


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


def test_loop_executes_sensitive_action_with_matching_approval():
    action = {"tool": "repo.apply_patch", "arguments": {"path": "src/a.py", "old_text": "a", "new_text": "b"}}
    secret = "test-review-secret"
    task = {
        "task_id": "approval-2",
        "issue_text": "Modify a.py",
        "require_human_approval_actions": ["repo.apply_patch"],
        "human_approval_secret": secret,
        "human_approval": create_human_approval(action, reviewer="security-reviewer", secret=secret),
    }

    actions = iter([action, {"tool": "task.finish", "arguments": {}}])
    result = run_loop(
        task,
        model_generate=lambda _: next(actions),
        sandbox_execute=lambda _: {"status": "ok"},
        verify=lambda: VerificationReport(accepted=True, patch_valid=True),
    )

    assert result["status"] == "accepted"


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
