from iterexa.data.quality import build_quality_report, write_quality_report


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
