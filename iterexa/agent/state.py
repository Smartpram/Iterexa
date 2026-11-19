from dataclasses import dataclass, field


@dataclass
class AgentState:
    task_id: str
    steps: int = 0
    plan: str = ""
    failures: list[str] = field(default_factory=list)
    recent_events: list[dict] = field(default_factory=list)
