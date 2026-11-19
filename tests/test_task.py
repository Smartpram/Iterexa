from iterexa.data.schemas import Task


def test_task_serialization_preserves_policy():
    task = Task(
        task_id="task-1",
        issue_text="Fix parser",
        repository_url="https://github.com/example/project.git",
        base_commit="abc123",
        forbidden_paths=["infra/prod/**"],
        acceptance_commands=["pytest -q"],
    )

    serialized = task.as_dict()

    assert serialized["network_policy"] == "deny"
    assert serialized["base_commit"] == "abc123"
    assert serialized["acceptance_command_retries"] == 0
    assert serialized["acceptance_command_retry_backoff_seconds"] == 0
