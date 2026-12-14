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

    def run(self, dataset_path: str, provider=None) -> dict:
        if provider is None:
            return StageResult("tool-use-sft", "not-configured", dataset_path).as_dict()

        training_report = provider.run()
        status = "completed" if training_report.get("status") == "completed" else "blocked"
        artifact_path = training_report.get("artifact_path")
        result = StageResult("tool-use-sft", status, dataset_path, artifact_path)
        payload = result.as_dict()
        payload["training_report"] = training_report
        return payload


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
