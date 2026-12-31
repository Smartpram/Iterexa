import pytest

from iterexa.verifier.runtime import verify_in_repository, verify_in_sandbox


class _FakeDispatcher:
    def __init__(self, observation: dict | list[dict]):
        self.observations = observation if isinstance(observation, list) else [observation]
        self.calls = []

    def execute(self, action: dict, task: dict | None = None) -> dict:
        self.calls.append((action, task))
        if len(self.observations) > 1:
            return self.observations.pop(0)
        return self.observations[0]


class _FakeSandbox:
    def __init__(self, observations: list[dict], unified_diff: str = "diff --git a/x b/x\n"):
        self.observations = observations
        self.unified_diff = unified_diff
        self.execute_calls = []

    def execute(self, sandbox_id: str, action: dict) -> dict:
        self.execute_calls.append((sandbox_id, action))
        if self.observations:
            return self.observations.pop(0)
        return {"status": "error"}

    def snapshot(self, sandbox_id: str) -> dict:
        return {"status": "ok", "exit_code": 0, "unified_diff": self.unified_diff, "untracked_status": "clean"}


def test_verify_in_repository_requires_acceptance_commands():
    dispatcher = _FakeDispatcher({"status": "ok", "exit_code": 0})

    report = verify_in_repository(dispatcher, {"task_id": "t1", "acceptance_commands": []})

    assert report.accepted is False
    assert report.patch_valid is False
    assert "acceptance command" in report.details


def test_verify_in_repository_fails_closed_when_diff_capture_fails():
    dispatcher = _FakeDispatcher([
        {"status": "ok"},
        {"status": "error", "exit_code": 128, "diff": "diff --git a/x b/x\n"},
    ])
    report = verify_in_repository(dispatcher, {"acceptance_commands": ["pytest -q"]})
    assert report.accepted is False
    assert "unable to capture" in report.details


def test_verify_in_sandbox_fails_closed_when_snapshot_fails():
    class FailedSnapshotSandbox(_FakeSandbox):
        def snapshot(self, sandbox_id):
            return {"exit_code": 128, "unified_diff": "diff --git a/x b/x\n"}

    sandbox = FailedSnapshotSandbox([{"status": "ok"}])
    report = verify_in_sandbox(sandbox, "sandbox-1", {"acceptance_commands": ["pytest -q"]})
    assert report.accepted is False
    assert "unable to capture" in report.details


@pytest.mark.parametrize("environment", ["repository", "sandbox"])
@pytest.mark.parametrize("untracked_status", ["untracked", "error", None, False, "unexpected"])
def test_verifier_rejects_untracked_or_unknown_status_before_extra_tests(environment, untracked_status):
    snapshot = {
        "status": "ok",
        "exit_code": 0,
        "untracked_status": untracked_status,
        "diff": "diff --git a/x b/x\n",
        "unified_diff": "diff --git a/x b/x\n",
    }
    task = {"acceptance_commands": ["test"], "hidden_test_commands": ["hidden"]}
    if environment == "repository":
        dispatcher = _FakeDispatcher([{"status": "ok"}, snapshot])
        report = verify_in_repository(dispatcher, task)
        assert len(dispatcher.calls) == 2
    else:
        class SnapshotSandbox(_FakeSandbox):
            def snapshot(self, sandbox_id):
                return snapshot

        sandbox = SnapshotSandbox([{"status": "ok"}])
        report = verify_in_sandbox(sandbox, "sandbox-1", task)
        assert len(sandbox.execute_calls) == 1

    assert report.accepted is False
    assert report.patch_valid is False
    assert report.security_passed is False
    assert ("untracked nonignored" if untracked_status == "untracked" else "unable to capture") in report.details


@pytest.mark.parametrize("environment", ["repository", "sandbox"])
@pytest.mark.parametrize("missing_field", ["status", "exit_code", "untracked_status"])
def test_verifier_fails_closed_on_missing_snapshot_contract(environment, missing_field):
    snapshot = {
        "status": "ok", "exit_code": 0, "untracked_status": "clean",
        "diff": "diff --git a/x b/x\n", "unified_diff": "diff --git a/x b/x\n",
    }
    del snapshot[missing_field]
    if environment == "repository":
        dispatcher = _FakeDispatcher([{"status": "ok"}, snapshot])
        report = verify_in_repository(dispatcher, {"acceptance_commands": ["test"]})
    else:
        class SnapshotSandbox(_FakeSandbox):
            def snapshot(self, sandbox_id):
                return snapshot

        report = verify_in_sandbox(SnapshotSandbox([{"status": "ok"}]), "id", {"acceptance_commands": ["test"]})

    assert report.accepted is False
    assert report.security_passed is False
    assert "unable to capture" in report.details


@pytest.mark.parametrize("environment", ["repository", "sandbox"])
def test_verifier_fails_closed_without_exposing_snapshot_exception(environment):
    if environment == "repository":
        class RaisingDispatcher:
            def execute(self, action, task):
                if action["tool"] == "repo.diff":
                    raise OSError("private filename or content")
                return {"status": "ok"}

        report = verify_in_repository(RaisingDispatcher(), {"acceptance_commands": ["test"]})
    else:
        class RaisingSandbox(_FakeSandbox):
            def snapshot(self, sandbox_id):
                raise OSError("private filename or content")

        report = verify_in_sandbox(RaisingSandbox([{"status": "ok"}]), "id", {"acceptance_commands": ["test"]})

    assert report.accepted is False
    assert report.security_passed is False
    assert "unable to capture" in report.details
    assert "private" not in str(report)


def test_verify_in_repository_returns_accepted_on_success():
    dispatcher = _FakeDispatcher(
        [
            {"status": "ok", "exit_code": 0, "attempts_total": 2, "backoff_seconds_total": 3},
            {"status": "ok", "exit_code": 0, "untracked_status": "clean", "diff": "diff --git a/x b/x\n"},
        ]
    )
    task = {"task_id": "t2", "acceptance_commands": ["pytest -q"]}

    report = verify_in_repository(dispatcher, task)

    assert report.accepted is True
    assert report.patch_valid is True
    assert report.hidden_tests_passed is True
    assert report.regression_tests_passed is True
    assert report.details == "acceptance commands passed"
    assert report.acceptance_attempts_total == 2
    assert report.acceptance_backoff_seconds_total == 3
    assert dispatcher.calls[0][0]["tool"] == "test.run"
    assert dispatcher.calls[1][0]["tool"] == "repo.diff"


def test_verify_in_repository_blocks_python_security_finding():
    dispatcher = _FakeDispatcher(
        [
            {"status": "ok", "exit_code": 0},
            {
                "status": "ok",
                "exit_code": 0,
                "untracked_status": "clean",
                "diff": (
                    "diff --git a/src/security.py b/src/security.py\n"
                    "+++ b/src/security.py\n"
                    "@@ -1 +1 @@\n"
                    "+tempfile.mktemp()\n"
                ),
            },
        ]
    )

    report = verify_in_repository(dispatcher, {"task_id": "python-security", "acceptance_commands": ["pytest -q"]})

    assert report.accepted is False
    assert report.security_passed is False
    assert "SEC-PY-001" in report.security_blocking_rule_ids
    assert report.security_findings[0]["rule_id"] == "SEC-PY-001"


def test_verify_in_repository_blocks_forbidden_patch_scope():
    dispatcher = _FakeDispatcher(
        [
            {"status": "ok", "exit_code": 0},
            {
                "status": "ok",
                "exit_code": 0,
                "untracked_status": "clean",
                "diff": "diff --git a/.github/workflows/ci.yml b/.github/workflows/ci.yml\n+++ b/.github/workflows/ci.yml\n@@ -1 +1 @@\n+unsafe: true\n",
            },
        ]
    )

    report = verify_in_repository(
        dispatcher,
        {
            "task_id": "scope-security",
            "acceptance_commands": ["pytest -q"],
            "forbidden_paths": [".github/workflows/**"],
        },
    )

    assert report.accepted is False
    assert "SEC-PATCH-011" in report.security_blocking_rule_ids


def test_verify_in_repository_returns_rejected_on_failure():
    dispatcher = _FakeDispatcher(
        {"status": "error", "exit_code": 1, "stderr": "failed", "attempts_total": 3, "backoff_seconds_total": 6}
    )
    task = {"task_id": "t3", "acceptance_commands": ["pytest -q"]}

    report = verify_in_repository(dispatcher, task)

    assert report.accepted is False
    assert report.patch_valid is False
    assert "exit_code=1" in report.details
    assert report.acceptance_attempts_total == 3
    assert report.acceptance_backoff_seconds_total == 6


def test_verify_in_repository_rejects_success_without_patch():
    dispatcher = _FakeDispatcher(
        [
            {"status": "ok", "exit_code": 0, "attempts_total": 1, "backoff_seconds_total": 0},
            {"status": "ok", "exit_code": 0, "untracked_status": "clean", "diff": ""},
        ]
    )
    task = {"task_id": "t7", "acceptance_commands": ["pytest -q"]}

    report = verify_in_repository(dispatcher, task)

    assert report.accepted is False
    assert report.patch_valid is False
    assert "no repository patch" in report.details


def test_verify_in_repository_runs_hidden_and_regression_commands():
    dispatcher = _FakeDispatcher(
        [
            {"status": "ok", "exit_code": 0, "attempts_total": 1, "backoff_seconds_total": 0},
            {"status": "ok", "exit_code": 0, "untracked_status": "clean", "diff": "diff --git a/x b/x\n"},
            {"status": "ok"},
            {"status": "ok"},
            {"status": "ok", "exit_code": 0, "untracked_status": "clean", "diff": "diff --git a/x b/x\n"},
        ]
    )
    task = {
        "task_id": "t-hidden-regression-ok",
        "acceptance_commands": ["pytest -q"],
        "hidden_test_commands": ["pytest -q hidden"],
        "regression_test_commands": ["pytest -q regression"],
    }

    report = verify_in_repository(dispatcher, task)

    assert report.accepted is True
    assert report.hidden_tests_passed is True
    assert report.regression_tests_passed is True


@pytest.mark.parametrize("environment", ["repository", "sandbox"])
@pytest.mark.parametrize("final_status", ["untracked", "error"])
def test_verifier_rechecks_untracked_status_after_extra_commands(environment, final_status):
    initial = {
        "status": "ok", "exit_code": 0, "untracked_status": "clean",
        "diff": "diff --git a/x b/x\n", "unified_diff": "diff --git a/x b/x\n",
    }
    final = {**initial, "untracked_status": final_status}
    task = {"acceptance_commands": ["test"], "hidden_test_commands": ["hidden"]}
    if environment == "repository":
        dispatcher = _FakeDispatcher([{"status": "ok"}, initial, {"status": "ok"}, final])
        report = verify_in_repository(dispatcher, task)
        assert dispatcher.calls[-1][0]["tool"] == "repo.diff"
    else:
        class ChangingSandbox(_FakeSandbox):
            def __init__(self):
                super().__init__([{"status": "ok"}, {"status": "ok"}])
                self.snapshots = iter([initial, final])

            def snapshot(self, sandbox_id):
                return next(self.snapshots)

        report = verify_in_sandbox(ChangingSandbox(), "id", task)
    assert report.accepted is False
    assert report.security_passed is False
    assert ("untracked nonignored" if final_status == "untracked" else "unable to capture") in report.details


@pytest.mark.parametrize("environment", ["repository", "sandbox"])
def test_verifier_rescans_tracked_changes_after_extra_commands(environment):
    initial = {
        "status": "ok", "exit_code": 0, "untracked_status": "clean",
        "diff": "diff --git a/x b/x\n", "unified_diff": "diff --git a/x b/x\n",
    }
    unsafe = "diff --git a/src/a.py b/src/a.py\n+++ b/src/a.py\n@@ -1 +1 @@\n+tempfile.mktemp()\n"
    final = {**initial, "diff": unsafe, "unified_diff": unsafe}
    task = {"acceptance_commands": ["test"], "regression_test_commands": ["regression"]}
    if environment == "repository":
        report = verify_in_repository(_FakeDispatcher([{"status": "ok"}, initial, {"status": "ok"}, final]), task)
    else:
        class ChangingSandbox(_FakeSandbox):
            def __init__(self):
                super().__init__([{"status": "ok"}, {"status": "ok"}])
                self.snapshots = iter([initial, final])

            def snapshot(self, sandbox_id):
                return next(self.snapshots)

        report = verify_in_sandbox(ChangingSandbox(), "id", task)
    assert report.accepted is False
    assert report.security_passed is False
    assert "SEC-PY-001" in report.security_blocking_rule_ids


@pytest.mark.parametrize("environment", ["repository", "sandbox"])
@pytest.mark.parametrize("phase", ["hidden_test_commands", "regression_test_commands"])
@pytest.mark.parametrize("change", ["same", "modified", "added", "removed", "empty", "whitespace"])
def test_verifier_requires_same_tracked_diff_after_extra_commands(environment, phase, change):
    first = "diff --git a/x b/x\n--- a/x\n+++ b/x\n@@ -1 +1 @@\n-old\n+new\n"
    second = "diff --git a/y b/y\n--- a/y\n+++ b/y\n@@ -1 +1 @@\n-before\n+after\n"
    initial_diff = first + second
    final_diff = {
        "same": initial_diff,
        "modified": initial_diff.replace("+new", "+different"),
        "added": initial_diff + "diff --git a/z b/z\nnew file mode 100644\n",
        "removed": first,
        "empty": "",
        "whitespace": initial_diff + "\n",
    }[change]
    initial = {
        "status": "ok", "exit_code": 0, "untracked_status": "clean",
        "diff": initial_diff, "unified_diff": initial_diff,
    }
    final = {**initial, "diff": final_diff, "unified_diff": final_diff}
    task = {"acceptance_commands": ["test"], phase: ["extra"]}
    if environment == "repository":
        dispatcher = _FakeDispatcher([{"status": "ok"}, initial, {"status": "ok"}, final])
        report = verify_in_repository(dispatcher, task)
        assert [action["tool"] for action, _ in dispatcher.calls] == [
            "test.run", "repo.diff", "shell.exec", "repo.diff",
        ]
    else:
        class ChangingSandbox(_FakeSandbox):
            def __init__(self):
                super().__init__([{"status": "ok"}, {"status": "ok"}])
                self.snapshots = iter([initial, final])

            def snapshot(self, sandbox_id):
                return next(self.snapshots)

        sandbox = ChangingSandbox()
        report = verify_in_sandbox(sandbox, "id", task)
        assert len(sandbox.execute_calls) == 2

    if change == "same":
        assert report.accepted is True
        assert report.patch_valid is True
        assert report.security_passed is True
    else:
        assert report.accepted is False
        assert report.patch_valid is False
        assert report.security_passed is False
        assert "patch changed" in report.details


def test_verify_in_repository_rejects_hidden_verification_failure():
    dispatcher = _FakeDispatcher(
        [
            {"status": "ok", "exit_code": 0, "attempts_total": 1, "backoff_seconds_total": 0},
            {"status": "ok", "exit_code": 0, "untracked_status": "clean", "diff": "diff --git a/x b/x\n"},
            {"status": "error", "exit_code": 1},
        ]
    )
    task = {
        "task_id": "t-hidden-regression-fail",
        "acceptance_commands": ["pytest -q"],
        "hidden_test_commands": ["pytest -q hidden"],
    }

    report = verify_in_repository(dispatcher, task)

    assert report.accepted is False
    assert report.hidden_tests_passed is False


def test_verify_in_sandbox_retries_and_succeeds():
    sandbox = _FakeSandbox(observations=[{"status": "error"}, {"status": "ok"}])
    task = {
        "task_id": "t4",
        "acceptance_commands": ["pytest -q"],
        "acceptance_command_timeout_seconds": 11,
        "acceptance_command_retries": 1,
    }

    report = verify_in_sandbox(sandbox, "sandbox-1", task)

    assert report.accepted is True
    assert report.patch_valid is True
    assert report.acceptance_attempts_total == 2
    assert report.acceptance_backoff_seconds_total == 0
    assert len(sandbox.execute_calls) == 2
    assert sandbox.execute_calls[0][1]["arguments"]["timeout"] == 11


def test_verify_in_sandbox_blocks_python_security_finding():
    diff = (
        "diff --git a/src/security.py b/src/security.py\n"
        "+++ b/src/security.py\n"
        "@@ -1 +1 @@\n"
        "+context = ssl._create_unverified_context()\n"
    )
    sandbox = _FakeSandbox(observations=[{"status": "ok"}], unified_diff=diff)

    report = verify_in_sandbox(sandbox, "sandbox-1", {"acceptance_commands": ["pytest -q"]})

    assert report.accepted is False
    assert report.security_passed is False
    assert "SEC-PY-002" in report.security_blocking_rule_ids


def test_verify_in_sandbox_fails_after_retries_exhausted():
    sandbox = _FakeSandbox(observations=[{"status": "error"}, {"status": "error"}, {"status": "error"}])
    task = {
        "task_id": "t5",
        "acceptance_commands": ["pytest -q"],
        "acceptance_command_retries": 2,
    }

    report = verify_in_sandbox(sandbox, "sandbox-1", task)

    assert report.accepted is False
    assert report.patch_valid is False
    assert "after 3 attempt(s)" in report.details
    assert report.acceptance_attempts_total == 3
    assert report.acceptance_backoff_seconds_total == 0


def test_verify_in_sandbox_applies_exponential_backoff(monkeypatch):
    delays = []
    monkeypatch.setattr("iterexa.verifier.runtime.time.sleep", delays.append)

    sandbox = _FakeSandbox(observations=[{"status": "error"}, {"status": "error"}, {"status": "ok"}])
    task = {
        "task_id": "t6",
        "acceptance_commands": ["pytest -q"],
        "acceptance_command_retries": 2,
        "acceptance_command_retry_backoff_seconds": 3,
    }

    report = verify_in_sandbox(sandbox, "sandbox-1", task)

    assert report.accepted is True
    assert report.patch_valid is True
    assert report.acceptance_attempts_total == 3
    assert report.acceptance_backoff_seconds_total == 9
    assert delays == [3, 6]
