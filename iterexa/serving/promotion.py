from pathlib import Path

from iterexa.data.result import ResultBundle
from iterexa.models.manifest_store import write_run_manifest
from iterexa.models.registry import REFERENCE_MODEL


def persist_reference_run(result: ResultBundle, output_dir: str = ".model_registry") -> Path:
    """Store the current reference-model run manifest for auditing and later promotion gates."""
    return write_run_manifest(model=REFERENCE_MODEL, result=result, output_dir=output_dir)
