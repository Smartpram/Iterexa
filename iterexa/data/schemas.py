from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Task:
    task_id: str
    issue_text: str
    repository_url: str
    base_commit: str
    allowed_paths: list[str] = field(default_factory=lambda: ["**"])
    forbidden_paths: list[str] = field(default_factory=list)
    acceptance_commands: list[str] = field(default_factory=list)
    hidden_test_commands: list[str] = field(default_factory=list)
    regression_test_commands: list[str] = field(default_factory=list)
    acceptance_command_timeout_seconds: int = 300
    acceptance_command_retries: int = 0
    acceptance_command_retry_backoff_seconds: int = 0
    max_steps: int = 80
    max_wall_seconds: int = 1800
    network_policy: str = "deny"
    require_human_approval_actions: list[str] = field(default_factory=list)
    human_approval: dict = field(default_factory=dict)
    human_approval_secret: str = ""

    def as_dict(self) -> dict:
        return asdict(self)
