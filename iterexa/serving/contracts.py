from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class TaskRequestEnvelope:
    task: dict

    @staticmethod
    def from_dict(payload: dict) -> "TaskRequestEnvelope":
        if not isinstance(payload, dict):
            raise ValueError("request must be an object")
        task = payload.get("task")
        if not isinstance(task, dict):
            raise ValueError("request.task must be an object")
        return TaskRequestEnvelope(task=task)


@dataclass(frozen=True)
class TaskResponseEnvelope:
    task_id: str
    status: str
    trajectory_path: str | None
    bundle: dict

    def as_dict(self) -> dict:
        return asdict(self)
