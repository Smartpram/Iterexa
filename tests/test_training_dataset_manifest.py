import json

import pytest

from iterexa.training.dataset_manifest import TrainingDatasetManifest, write_training_dataset_manifest


def test_training_dataset_manifest_writes_provenance(tmp_path):
    manifest = TrainingDatasetManifest(
        name="iterexa-tool-use-v1",
        version="1",
        stage="tool-use-sft",
        source_uri="datasets/tool-use-v1.jsonl",
        license_source="MIT",
        quality_report_uri="reports/tool-use-v1-quality.json",
    )
    path = write_training_dataset_manifest(manifest=manifest, output_path=str(tmp_path / "dataset.json"))
    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["stage"] == "tool-use-sft"


def test_training_dataset_manifest_rejects_missing_provenance(tmp_path):
    manifest = TrainingDatasetManifest("", "1", "preference", "", "", "")
    with pytest.raises(ValueError, match="training dataset provenance is incomplete"):
        write_training_dataset_manifest(manifest=manifest, output_path=str(tmp_path / "dataset.json"))
