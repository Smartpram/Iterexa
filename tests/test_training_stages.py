from iterexa.training.stages import ExecutionRLStage, PreferenceStage, RepositorySFTStage, ToolUseSFTStage


def test_training_stage_contracts_return_explicit_not_configured_status():
    stages = [ToolUseSFTStage(), RepositorySFTStage(), PreferenceStage(), ExecutionRLStage()]
    for stage in stages:
        result = stage.run("datasets/v1.json")
        assert result["status"] == "not-configured"
        assert result["dataset_path"] == "datasets/v1.json"
