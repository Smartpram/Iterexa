from iterexa.data.schemas import Task
from urllib.parse import urlparse


REQUIRED_FIELDS = ("task_id", "issue_text", "repository_url", "base_commit")


def parse_task_request(request: dict) -> Task:
    """Parse an intake request with a top-level task object."""
    if not isinstance(request, dict):
        raise ValueError("request must be an object")

    payload = request.get("task")
    if not isinstance(payload, dict):
        raise ValueError("request.task must be an object")
    return validate_task_payload(payload)


def validate_task_payload(payload: dict) -> Task:
    """Validate intake payload and normalize into a Task schema."""
    if not isinstance(payload, dict):
        raise ValueError("task payload must be an object")

    missing = [field for field in REQUIRED_FIELDS if not payload.get(field)]
    if missing:
        raise ValueError(f"missing required task fields: {', '.join(missing)}")

    task = Task(**payload)

    parsed = urlparse(task.repository_url)
    if parsed.scheme != "https" or parsed.hostname != "github.com":
        raise ValueError("MVP supports public GitHub repositories over https only")
    if parsed.username or parsed.password:
        raise ValueError("repository_url must not contain credentials")

    if task.network_policy != "deny":
        raise ValueError("only deny network policy is supported in MVP")
    if task.max_steps <= 0:
        raise ValueError("max_steps must be positive")
    if task.max_wall_seconds <= 0:
        raise ValueError("max_wall_seconds must be positive")
    if task.acceptance_command_timeout_seconds <= 0:
        raise ValueError("acceptance_command_timeout_seconds must be positive")
    if task.acceptance_command_timeout_seconds > task.max_wall_seconds:
        raise ValueError("acceptance_command_timeout_seconds must be <= max_wall_seconds")
    if task.acceptance_command_retries < 0:
        raise ValueError("acceptance_command_retries must be non-negative")
    if task.acceptance_command_retry_backoff_seconds < 0:
        raise ValueError("acceptance_command_retry_backoff_seconds must be non-negative")
    if task.acceptance_command_retry_backoff_seconds > 60:
        raise ValueError("acceptance_command_retry_backoff_seconds must be <= 60")

    for field_name in ("hidden_test_commands", "regression_test_commands"):
        commands = getattr(task, field_name)
        if not isinstance(commands, list):
            raise ValueError(f"{field_name} must be a list")
        if any(not isinstance(command, str) or not command.strip() for command in commands):
            raise ValueError(f"{field_name} must contain only non-empty strings")

    return task
