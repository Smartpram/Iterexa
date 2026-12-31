from pathlib import Path

from iterexa.data.result import ResultBundle
from iterexa.models.manifest_store import write_run_manifest
from iterexa.models.registry import build_reference_model


def persist_reference_run(
    result: ResultBundle,
    output_dir: str = ".model_registry",
    repository_root: str | None = None,
) -> Path:
    """Store a run manifest; the task repository is not tool provenance evidence."""
    model = build_reference_model(repository_root=repository_root)
    return write_run_manifest(model=model, result=result, output_dir=output_dir)
