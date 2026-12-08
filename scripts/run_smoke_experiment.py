import argparse
import json
from pathlib import Path

from iterexa.evaluation.benchmark import evaluate_json_actions, write_frozen_smoke_tasks
from iterexa.training.dataset import validate_tool_dataset
from iterexa.training.trainer import LocalLoraTrainer, SmokeTrainingConfig


def stub_model(prompt: str) -> dict:
    return {"tool": "task.finish", "arguments": {}, "prompt": prompt}


def main() -> int:
    parser = argparse.ArgumentParser(description="Offline-capable Iterexa baseline/post-training smoke experiment")
    parser.add_argument("--base-model", default="")
    parser.add_argument("--dataset", default="datasets/tool-smoke-v1.jsonl")
    parser.add_argument("--output-dir", default="experiments/tool-smoke-v1")
    parser.add_argument("--max-steps", type=int, default=20)
    args = parser.parse_args()

    root = Path.cwd()
    output = root / args.output_dir
    output.mkdir(parents=True, exist_ok=True)

    benchmark_path = output / "benchmark.json"
    write_frozen_smoke_tasks(str(benchmark_path))

    baseline = evaluate_json_actions(model_callable=stub_model, benchmark_path=str(benchmark_path))
    (output / "baseline.json").write_text(json.dumps(baseline, indent=2), encoding="utf-8")

    dataset_path = root / args.dataset
    dataset_validation = validate_tool_dataset(str(dataset_path))

    training = LocalLoraTrainer(
        config=SmokeTrainingConfig(
            base_model=args.base_model,
            dataset_path=str(dataset_path),
            output_dir=str(output / "adapter"),
            max_steps=args.max_steps,
        )
    ).run()

    report = {
        "status": "ready" if args.base_model and dataset_validation["valid"] else "blocked",
        "baseline": baseline,
        "dataset_validation": dataset_validation,
        "training": training,
        "benchmark_path": str(benchmark_path),
    }
    (output / "comparison.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
