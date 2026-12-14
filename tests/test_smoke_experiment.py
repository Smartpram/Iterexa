import json

from iterexa.evaluation.benchmark import evaluate_json_actions, write_frozen_smoke_tasks
from iterexa.training.dataset import validate_tool_dataset
from iterexa.training.trainer import LocalLoraTrainer, SmokeTrainingConfig


def test_frozen_benchmark_is_complete(tmp_path):
    path = write_frozen_smoke_tasks(str(tmp_path / "benchmark.json"))
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["seed"] == 42
    assert payload["dataset_version"] == "1"
    assert payload["scorer_version"] == "iterexa-exact-action-v1"
    assert payload["runtime_image"]
    assert len(payload["tasks"]) == 5


def test_tool_dataset_validation(tmp_path):
    dataset = tmp_path / "tool.jsonl"
    dataset.write_text(
        json.dumps({"task_id":"1","source":"fixture","license":"MIT","messages":[{"role":"system","content":"x"},{"role":"assistant","content":"{}"}]}) + "\n",
        encoding="utf-8",
    )
    result = validate_tool_dataset(str(dataset))
    assert result["valid"] is True
    assert result["record_count"] == 1


def test_trainer_blocks_missing_base_model(tmp_path):
    result = LocalLoraTrainer(config=SmokeTrainingConfig(
        base_model=str(tmp_path / "missing-model"),
        dataset_path=str(tmp_path / "missing.jsonl"),
        output_dir=str(tmp_path / "adapter"),
    )).run()
    assert result["status"] == "blocked"


def test_benchmark_evaluation_is_repeatable(tmp_path):
    benchmark = write_frozen_smoke_tasks(str(tmp_path / "benchmark.json"))
    model = lambda prompt: {"tool":"task.finish","arguments":{}}
    first = evaluate_json_actions(model_callable=model, benchmark_path=str(benchmark))
    second = evaluate_json_actions(model_callable=model, benchmark_path=str(benchmark))
    for result in (first, second):
        assert result["total"] == 5
        assert result["passed"] == 1
        assert result["scorer_version"] == "iterexa-exact-action-v1"
    assert first["pass_rate"] == second["pass_rate"]
