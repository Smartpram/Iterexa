from iterexa.data.quality import (
    assign_reproducible_split,
    build_quality_report,
    validate_dataset_jsonl,
    write_quality_report,
)
from iterexa.training.dataset import build_verified_tool_dataset


def test_quality_report_accepts_clean_provenance(tmp_path):
    report = build_quality_report([
        {"record_id": "r1", "source_uri": "https://github.com/example/repo", "license_source": "MIT", "content": "hello"},
    ])
    assert report.accepted is True
    assert report.duplicate_count == 0
    assert report.contamination_count == 0


def test_quality_report_rejects_duplicates_contamination_and_missing_provenance(tmp_path):
    records = [
        {"record_id": "r1", "source_uri": "", "license_source": "", "content": "same", "benchmark_contamination": True},
        {"record_id": "r2", "source_uri": "repo2", "license_source": "Apache-2.0", "content": "same"},
    ]
    report = build_quality_report(records)
    assert report.accepted is False
    assert report.duplicate_count == 1
    assert report.contamination_count == 1
    assert report.missing_provenance_count == 1

    path = write_quality_report(report, str(tmp_path / "quality.json"))
    assert path.exists()


def test_dataset_jsonl_pipeline_and_family_split_are_deterministic(tmp_path):
    dataset = tmp_path / "dataset.jsonl"
    dataset.write_text('{"task_id":"1","source":"https://github.com/example/repo","license":"MIT","messages":[]}\n', encoding="utf-8")
    report = tmp_path / "quality.json"

    result = validate_dataset_jsonl(str(dataset), str(report))

    assert result["accepted"] is True
    assert result["record_count"] == 1
    assert assign_reproducible_split("https://github.com/example/repo") == assign_reproducible_split("https://github.com/example/repo")


def test_verified_tool_dataset_builder_writes_split(tmp_path):
    source = tmp_path / "source.jsonl"
    source.write_text('{"task_id":"1","source":"https://github.com/example/repo","license":"MIT","messages":[{"role":"assistant","content":"{}"}]}\n', encoding="utf-8")
    target = tmp_path / "verified.jsonl"

    result = build_verified_tool_dataset(str(source), str(target))

    assert result["valid"] is True
    assert result["record_count"] == 1
    assert '"split"' in target.read_text(encoding="utf-8")
