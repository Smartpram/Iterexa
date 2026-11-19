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
    max_steps: int = 80
    max_wall_seconds: int = 1800
    network_policy: str = "deny"

    def as_dict(self) -> dict:
        return asdict(self)
