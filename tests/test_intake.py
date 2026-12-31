import pytest

from iterexa.data.intake import parse_task_request, validate_task_payload


def test_intake_accepts_valid_payload():
    task = validate_task_payload(
        {
            "task_id": "task-1",
            "issue_text": "Fix parser",
            "repository_url": "https://github.com/example/project.git",
            "base_commit": "abc123",
            "acceptance_commands": ["pytest -q"],
        }
    )

    assert task.task_id == "task-1"
    assert task.network_policy == "deny"


def test_intake_rejects_missing_required_field():
    with pytest.raises(ValueError, match="missing required"):
        validate_task_payload(
            {
                "task_id": "task-2",
                "issue_text": "Fix parser",
                "repository_url": "https://github.com/example/project.git",
            }
        )


@pytest.mark.parametrize("task_id", ["../escape", "nested/task", "-starts-with-dash", "x" * 129])
def test_intake_rejects_unsafe_task_id(task_id):
    with pytest.raises(ValueError, match="safe identifier"):
        validate_task_payload(
            {
                "task_id": task_id,
                "issue_text": "Fix parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
            }
        )


def test_intake_rejects_client_supplied_approval_secret():
    with pytest.raises(ValueError, match="trusted runtime"):
        validate_task_payload(
            {
                "task_id": "approval-secret-injection",
                "issue_text": "Fix parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
                "human_approval_secret": "client-controlled-key-value-that-must-not-be-trusted",
            }
        )


def test_parse_task_request_accepts_nested_task_payload():
    task = parse_task_request(
        {
            "task": {
                "task_id": "task-3",
                "issue_text": "Fix parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
            }
        }
    )

    assert task.task_id == "task-3"


def test_parse_task_request_rejects_missing_task_object():
    with pytest.raises(ValueError, match="request.task"):
        parse_task_request({"not_task": {}})


def test_intake_rejects_non_github_repository():
    with pytest.raises(ValueError, match="public GitHub"):
        validate_task_payload(
            {
                "task_id": "task-4",
                "issue_text": "Fix parser",
                "repository_url": "https://gitlab.com/example/project.git",
                "base_commit": "abc123",
            }
        )


def test_intake_rejects_credentialed_repository_url():
    with pytest.raises(ValueError, match="must not contain credentials"):
        validate_task_payload(
            {
                "task_id": "task-5",
                "issue_text": "Fix parser",
                "repository_url": "https://token@github.com/example/project.git",
                "base_commit": "abc123",
            }
        )


def test_intake_rejects_non_positive_acceptance_timeout():
    with pytest.raises(ValueError, match="acceptance_command_timeout_seconds must be positive"):
        validate_task_payload(
            {
                "task_id": "task-6",
                "issue_text": "Fix parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
                "acceptance_command_timeout_seconds": 0,
            }
        )


def test_intake_rejects_acceptance_timeout_above_wall_budget():
    with pytest.raises(ValueError, match="acceptance_command_timeout_seconds must be <= max_wall_seconds"):
        validate_task_payload(
            {
                "task_id": "task-7",
                "issue_text": "Fix parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
                "max_wall_seconds": 10,
                "acceptance_command_timeout_seconds": 11,
            }
        )


def test_intake_rejects_negative_acceptance_retries():
    with pytest.raises(ValueError, match="acceptance_command_retries must be non-negative"):
        validate_task_payload(
            {
                "task_id": "task-8",
                "issue_text": "Fix parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
                "acceptance_command_retries": -1,
            }
        )


def test_intake_rejects_negative_acceptance_retry_backoff():
    with pytest.raises(ValueError, match="acceptance_command_retry_backoff_seconds must be non-negative"):
        validate_task_payload(
            {
                "task_id": "task-9",
                "issue_text": "Fix parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
                "acceptance_command_retry_backoff_seconds": -1,
            }
        )


def test_intake_rejects_excessive_acceptance_retry_backoff():
    with pytest.raises(ValueError, match="acceptance_command_retry_backoff_seconds must be <= 60"):
        validate_task_payload(
            {
                "task_id": "task-10",
                "issue_text": "Fix parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
                "acceptance_command_retry_backoff_seconds": 61,
            }
        )


def test_intake_rejects_invalid_hidden_test_commands():
    with pytest.raises(ValueError, match="hidden_test_commands"):
        validate_task_payload(
            {
                "task_id": "task-hidden-invalid",
                "issue_text": "Fix parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
                "hidden_test_commands": [""],
            }
        )


def test_intake_rejects_invalid_regression_test_commands():
    with pytest.raises(ValueError, match="regression_test_commands"):
        validate_task_payload(
            {
                "task_id": "task-regression-invalid",
                "issue_text": "Fix parser",
                "repository_url": "https://github.com/example/project.git",
                "base_commit": "abc123",
                "regression_test_commands": "pytest -q",
            }
        )
