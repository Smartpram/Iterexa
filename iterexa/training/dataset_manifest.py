import json
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class TrainingDatasetManifest:
    name: str
    version: str
    stage: str
    source_uri: str
    license_source: str
    quality_report_uri: str


def write_training_dataset_manifest(
    *,
    manifest: TrainingDatasetManifest,
    output_path: str,
) -> Path:
    required = asdict(manifest)
    missing = [name for name, value in required.items() if not str(value).strip()]
    if missing:
        raise ValueError("training dataset provenance is incomplete: " + ", ".join(missing))

    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(required, indent=2), encoding="utf-8")
    return path
