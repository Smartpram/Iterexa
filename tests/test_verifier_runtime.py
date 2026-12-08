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
        return {"unified_diff": self.unified_diff}


def test_verify_in_repository_requires_acceptance_commands():
    dispatcher = _FakeDispatcher({"status": "ok", "exit_code": 0})

    report = verify_in_repository(dispatcher, {"task_id": "t1", "acceptance_commands": []})

    assert report.accepted is False
    assert report.patch_valid is False
    assert "acceptance command" in report.details


def test_verify_in_repository_returns_accepted_on_success():
    dispatcher = _FakeDispatcher(
        [
            {"status": "ok", "exit_code": 0, "attempts_total": 2, "backoff_seconds_total": 3},
            {"status": "ok", "diff": "diff --git a/x b/x\n"},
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
            {"status": "ok", "diff": ""},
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
            {"status": "ok", "diff": "diff --git a/x b/x\n"},
            {"status": "ok"},
            {"status": "ok"},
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


def test_verify_in_repository_rejects_hidden_verification_failure():
    dispatcher = _FakeDispatcher(
        [
            {"status": "ok", "exit_code": 0, "attempts_total": 1, "backoff_seconds_total": 0},
            {"status": "ok", "diff": "diff --git a/x b/x\n"},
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
