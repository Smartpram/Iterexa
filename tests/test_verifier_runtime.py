from iterexa.verifier.runtime import verify_in_repository


class _FakeDispatcher:
    def __init__(self, observation: dict):
        self.observation = observation
        self.calls = []

    def execute(self, action: dict, task: dict | None = None) -> dict:
        self.calls.append((action, task))
        return self.observation


def test_verify_in_repository_requires_acceptance_commands():
    dispatcher = _FakeDispatcher({"status": "ok", "exit_code": 0})

    report = verify_in_repository(dispatcher, {"task_id": "t1", "acceptance_commands": []})

    assert report.accepted is False
    assert report.patch_valid is False
    assert "acceptance command" in report.details


def test_verify_in_repository_returns_accepted_on_success():
    dispatcher = _FakeDispatcher({"status": "ok", "exit_code": 0})
    task = {"task_id": "t2", "acceptance_commands": ["pytest -q"]}

    report = verify_in_repository(dispatcher, task)

    assert report.accepted is True
    assert report.patch_valid is True
    assert report.hidden_tests_passed is True
    assert report.regression_tests_passed is True
    assert report.details == "acceptance commands passed"
    assert dispatcher.calls[0][0]["tool"] == "test.run"


def test_verify_in_repository_returns_rejected_on_failure():
    dispatcher = _FakeDispatcher({"status": "error", "exit_code": 1, "stderr": "failed"})
    task = {"task_id": "t3", "acceptance_commands": ["pytest -q"]}

    report = verify_in_repository(dispatcher, task)

    assert report.accepted is False
    assert report.patch_valid is False
    assert "exit_code=1" in report.details
