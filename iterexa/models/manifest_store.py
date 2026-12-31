import json
import re
from dataclasses import asdict
from pathlib import Path

from iterexa.data.result import ResultBundle
from iterexa.evaluation.gates import evaluate_mvp_gates
from iterexa.models.registry import ModelManifest


_SUPPLY_CHAIN_FIELDS = (
    "adapter_revision",
    "dataset_name",
    "dataset_revision",
    "runtime_image_digest",
    "tool_revision",
    "dependency_lock_sha256",
    "benchmark_version",
)


def _validate_model_provenance(model: ModelManifest) -> None:
    required_fields = (
        ("family", model.family),
        ("checkpoint", model.checkpoint),
        ("revision", model.revision),
        ("tokenizer_revision", model.tokenizer_revision),
        ("license_source", model.license_source),
        ("accepted_terms_record", model.accepted_terms_record),
    )
    missing = [name for name, value in required_fields if not value or value in {"PIN_EXACT_REVISION", "CHECKPOINT_REPOSITORY", "REQUIRED"}]
    if missing:
        raise ValueError("model provenance is incomplete; missing or placeholder fields: " + ", ".join(missing))


def _supply_chain_provenance(model: ModelManifest) -> dict:
    evidence = {name: getattr(model, name) for name in _SUPPLY_CHAIN_FIELDS}
    missing = [name for name, value in evidence.items() if not isinstance(value, str) or not value.strip()]
    invalid = []
    if evidence["dependency_lock_sha256"] and not re.fullmatch(
        r"[0-9a-fA-F]{64}", evidence["dependency_lock_sha256"]
    ):
        invalid.append("dependency_lock_sha256")
    if evidence["runtime_image_digest"] and not re.fullmatch(
        r"sha256:[0-9a-fA-F]{64}", evidence["runtime_image_digest"]
    ):
        invalid.append("runtime_image_digest")
    return {
        "complete": not missing and not invalid,
        "missing_fields": missing,
        "invalid_fields": invalid,
        "evidence": evidence,
    }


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

    independent_gates = evaluate_mvp_gates(result).as_dict()
    gate_payload = result.gates if isinstance(result.gates, dict) else independent_gates
    supply_chain = _supply_chain_provenance(model)
    verification = result.verification
    promotion_eligible = bool(
        gate_payload.get("passed") is True
        and independent_gates["passed"] is True
        and result.status == "accepted"
        and verification.accepted is True
        and verification.hidden_tests_passed is True
        and verification.regression_tests_passed is True
        and verification.patch_valid is True
        and verification.security_passed is True
        and not verification.security_blocking_rule_ids
        and supply_chain["complete"]
    )

    payload = {
        "manifest_schema_version": 2,
        "model": asdict(model),
        "evaluation": {
            "task_id": result.task_id,
            "status": result.status,
            "verification": asdict(result.verification),
            "files_changed_estimate": result.patch.files_changed_estimate,
            "mvp_gates": gate_payload,
            "supply_chain_gate": supply_chain["complete"],
            "promotion_eligible": promotion_eligible,
        },
        "provenance": {
            "trajectory_path": result.trajectory_path,
            "accepted_terms_record": model.accepted_terms_record,
            "model_revision": model.revision,
            "tokenizer_revision": model.tokenizer_revision,
            "checkpoint": model.checkpoint,
            "supply_chain": supply_chain,
        },
        "security": {
            "passed": result.verification.security_passed,
            "blocking_rule_ids": list(result.verification.security_blocking_rule_ids),
            "findings": list(result.verification.security_findings),
            "approval_decisions": list(result.approval_decisions),
        },
    }

    _validate_model_provenance(model)

    path = root / f"{run_name}.json"
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path
