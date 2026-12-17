import json

from iterexa.training.stages import ExecutionRLStage, PreferenceStage, RepositorySFTStage, ToolUseSFTStage


def test_training_stage_contracts_return_explicit_status():
    tool = ToolUseSFTStage().run("datasets/v1.json")
    assert tool["status"] == "not-configured"

    repository = RepositorySFTStage().run("datasets/v1.json")
    assert repository["status"] == "blocked"

    for stage in (PreferenceStage(), ExecutionRLStage()):
        result = stage.run("datasets/v1.json")
        assert result["status"] == "not-configured"


def test_tool_use_stage_delegates_to_provider():
    class Provider:
        def run(self):
            return {"status": "blocked", "reason": "weights unavailable"}

    result = ToolUseSFTStage().run("datasets/v1.json", provider=Provider())
    assert result["status"] == "blocked"
    assert result["training_report"]["reason"] == "weights unavailable"


def test_repository_sft_requires_valid_promoted_artifact(tmp_path):
    missing = RepositorySFTStage().run("datasets/repository.json", "missing.json")
    assert missing["status"] == "blocked"

    failed = tmp_path / "failed.json"
    failed.write_text(json.dumps({"status": "blocked", "gates": {"capability": False, "correctness": False, "security": True, "efficiency": True}}), encoding="utf-8")
    blocked = RepositorySFTStage().run("datasets/repository.json", str(failed))
    assert blocked["status"] == "blocked"

    promoted = tmp_path / "promoted.json"
    promoted.write_text(json.dumps({"status": "promoted", "gates": {"capability": True, "correctness": True, "security": True, "efficiency": True}}), encoding="utf-8")
    ready = RepositorySFTStage().run("datasets/repository.json", str(promoted))
    assert ready["status"] == "ready"
