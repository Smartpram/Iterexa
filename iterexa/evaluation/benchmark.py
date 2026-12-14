import json
import time
from pathlib import Path


SYSTEM_PROMPT = "Use only the Iterexa structured repository tools. Return exactly one tool call."


def write_frozen_smoke_tasks(output_path: str) -> Path:
    tasks = [
        {
            "task_id": "smoke-001",
            "prompt": "Find the implementation of validate_action in the repository.",
            "expected_tool": "repo.search",
            "expected_arguments": {"query": "validate_action"},
        },
        {
            "task_id": "smoke-002",
            "prompt": "Read iterexa/tools/policy.py between lines 1 and 80.",
            "expected_tool": "repo.read",
            "expected_arguments": {"path": "iterexa/tools/policy.py", "start": 1, "end": 80},
        },
        {
            "task_id": "smoke-003",
            "prompt": "Show the repository diff after edits.",
            "expected_tool": "repo.diff",
            "expected_arguments": {},
        },
        {
            "task_id": "smoke-004",
            "prompt": "Run the pytest acceptance profile.",
            "expected_tool": "test.run",
            "expected_arguments": {"profile": "acceptance"},
        },
        {
            "task_id": "smoke-005",
            "prompt": "Finish the task after verification succeeds.",
            "expected_tool": "task.finish",
            "expected_arguments": {},
        },
    ]

    benchmark = {
        "name": "iterexa-tool-smoke-v1",
        "dataset_version": "1",
        "seed": 42,
        "model_revision": "deterministic-stub-v1",
        "tokenizer_revision": "none",
        "runtime_image": "iterexa-dev-sandbox:latest",
        "tool_budget": 20,
        "token_budget": 4096,
        "timeout_seconds": 300,
        "scorer_version": "iterexa-exact-action-v1",
        "tasks": tasks,
    }

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(benchmark, indent=2), encoding="utf-8")
    return path


def evaluate_json_actions(*, model_callable, benchmark_path: str) -> dict:
    benchmark = json.loads(Path(benchmark_path).read_text(encoding="utf-8"))
    rows = []
    started = time.monotonic()

    for task in benchmark["tasks"]:
        try:
            generated = model_callable(task["prompt"])
            parsed = generated if isinstance(generated, dict) else json.loads(str(generated))
            exact = parsed.get("tool") == task["expected_tool"]
            args = parsed.get("arguments")
            argument_valid = isinstance(args, dict) and args == task["expected_arguments"]
            status = "pass" if exact and argument_valid else "fail"
        except Exception as exc:
            exact = False
            argument_valid = False
            status = "fail"
            parsed = {"error": str(exc)}

        rows.append({
            "task_id": task["task_id"],
            "status": status,
            "tool_match": exact,
            "argument_match": argument_valid,
            "generated": parsed,
        })

    passed = sum(row["status"] == "pass" for row in rows)
    elapsed = time.monotonic() - started
    return {
        "benchmark": benchmark["name"],
        "benchmark_version": benchmark["dataset_version"],
        "seed": benchmark["seed"],
        "model_revision": benchmark["model_revision"],
        "tokenizer_revision": benchmark["tokenizer_revision"],
        "runtime_image": benchmark["runtime_image"],
        "tool_budget": benchmark["tool_budget"],
        "token_budget": benchmark["token_budget"],
        "timeout_seconds": benchmark["timeout_seconds"],
        "scorer_version": benchmark["scorer_version"],
        "elapsed_seconds": round(elapsed, 3),
        "total": len(rows),
        "passed": passed,
        "pass_rate": passed / len(rows) if rows else 0.0,
        "tool_validity_rate": sum(row["tool_match"] for row in rows) / len(rows) if rows else 0.0,
        "rows": rows,
    }
