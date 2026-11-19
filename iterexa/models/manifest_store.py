import json
from dataclasses import asdict
from pathlib import Path

from iterexa.data.result import ResultBundle
from iterexa.evaluation.gates import evaluate_mvp_gates
from iterexa.models.registry import ModelManifest


def write_run_manifest(
    *,
    model: ModelManifest,
    result: ResultBundle,
    output_dir: str = ".model_registry",
    run_id: str | None = None,
) -> Path:
    """Persist a model-run manifest for reproducibility and promotion decisions."""
    root = Path(output_dir)
    root.mkdir(parents=True, exist_ok=True)
    run_name = run_id or result.task_id

    gate_payload = result.gates if isinstance(result.gates, dict) else evaluate_mvp_gates(result).as_dict()

    payload = {
        "model": asdict(model),
        "evaluation": {
            "task_id": result.task_id,
            "status": result.status,
            "verification": asdict(result.verification),
            "files_changed_estimate": result.patch.files_changed_estimate,
            "mvp_gates": gate_payload,
        },
        "provenance": {
            "trajectory_path": result.trajectory_path,
            "accepted_terms_record": model.accepted_terms_record,
        },
    }

    path = root / f"{run_name}.json"
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path
