from dataclasses import asdict, dataclass
from typing import Protocol


class TrainingStage(Protocol):
    name: str

    def run(self, dataset_path: str) -> dict:
        ...


@dataclass(frozen=True)
class StageResult:
    stage: str
    status: str
    dataset_path: str
    artifact_path: str | None = None

    def as_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ToolUseSFTStage:
    name: str = "tool-use-sft"

    def run(self, dataset_path: str) -> dict:
        return StageResult("tool-use-sft", "not-configured", dataset_path).as_dict()


@dataclass(frozen=True)
class RepositorySFTStage:
    name: str = "repository-sft"

    def run(self, dataset_path: str) -> dict:
        return StageResult("repository-sft", "not-configured", dataset_path).as_dict()


@dataclass(frozen=True)
class PreferenceStage:
    name: str = "preference"

    def run(self, dataset_path: str) -> dict:
        return StageResult("preference", "not-configured", dataset_path).as_dict()


@dataclass(frozen=True)
class ExecutionRLStage:
    name: str = "execution-rl"

    def run(self, dataset_path: str) -> dict:
        return StageResult("execution-rl", "not-configured", dataset_path).as_dict()
