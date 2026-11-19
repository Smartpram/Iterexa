import json
from pathlib import Path


class TrajectoryRecorder:
    def __init__(self, root: str = ".trajectories"):
        self.root = Path(root)

    def write(self, task_id: str, trajectory: dict) -> Path:
        self.root.mkdir(parents=True, exist_ok=True)
        path = self.root / f"{task_id}.json"
        path.write_text(json.dumps(trajectory, indent=2), encoding="utf-8")
        return path
