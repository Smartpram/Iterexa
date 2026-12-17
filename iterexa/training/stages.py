import json
from dataclasses import asdict, dataclass
from pathlib import Path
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


def validate_tool_sft_promotion_artifact(promotion_artifact: str) -> dict:
    path = Path(promotion_artifact)
    if not path.exists():
        return {"valid": False, "reason": f"promotion artifact missing: {promotion_artifact}"}
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as exc:
        return {"valid": False, "reason": f"promotion artifact unreadable: {exc}"}

    gates = payload.get("gates")
    if payload.get("status") != "promoted":
        return {"valid": False, "reason": "tool-use SFT promotion status is not promoted"}
    if not isinstance(gates, dict):
        return {"valid": False, "reason": "promotion artifact is missing gate results"}

    required = ("capability", "correctness", "security", "efficiency")
    failed = [name for name in required if gates.get(name) is not True]
    if failed:
        return {"valid": False, "reason": "promotion gates failed: " + ", ".join(failed)}

    return {"valid": True, "reason": "tool-use SFT promotion validated", "artifact": str(path)}


@dataclass(frozen=True)
class RepositorySFTStage:
    name: str = "repository-sft"

    def run(self, dataset_path: str, promotion_artifact: str = "") -> dict:
        validation = validate_tool_sft_promotion_artifact(promotion_artifact) if promotion_artifact else {
            "valid": False,
            "reason": "tool-use SFT promotion artifact is required",
        }
        if not validation["valid"]:
            return StageResult("repository-sft", "blocked", dataset_path).as_dict() | {
                "reason": validation["reason"]
            }
        return StageResult("repository-sft", "ready", dataset_path).as_dict() | {
            "promotion_artifact": validation["artifact"]
        }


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
