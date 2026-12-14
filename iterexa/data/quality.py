from dataclasses import asdict, dataclass, field
from hashlib import sha256
import json
from pathlib import Path


@dataclass(frozen=True)
class DatasetRecord:
    record_id: str
    source_uri: str
    license_source: str
    content_hash: str
    benchmark_contamination: bool = False


@dataclass(frozen=True)
class QualityReport:
    accepted: bool
    duplicate_count: int
    contamination_count: int
    missing_provenance_count: int
    records: list[dict] = field(default_factory=list)

    def as_dict(self) -> dict:
        return asdict(self)


def _hash_text(text: str) -> str:
    return sha256(text.encode("utf-8")).hexdigest()


def build_quality_report(records: list[dict]) -> QualityReport:
    seen_hashes: set[str] = set()
    duplicate_count = 0
    contamination_count = 0
    missing_provenance_count = 0
    normalized: list[dict] = []

    for record in records:
        content = str(record.get("content", ""))
        content_hash = _hash_text(content)
        source_uri = str(record.get("source_uri", ""))
        license_source = str(record.get("license_source", ""))

        if content_hash in seen_hashes:
            duplicate_count += 1
        seen_hashes.add(content_hash)

        contaminated = bool(record.get("benchmark_contamination", False))
        contamination_count += int(contaminated)
        missing_provenance_count += int(not source_uri or not license_source)

        normalized.append(
            DatasetRecord(
                record_id=str(record.get("record_id", content_hash[:12])),
                source_uri=source_uri,
                license_source=license_source,
                content_hash=content_hash,
                benchmark_contamination=contaminated,
            ).__dict__
        )

    accepted = duplicate_count == 0 and contamination_count == 0 and missing_provenance_count == 0
    return QualityReport(accepted, duplicate_count, contamination_count, missing_provenance_count, normalized)


_PLACEHOLDER_LICENSE_MARKERS = {
    "",
    "unknown",
    "tbd",
    "required",
    "proprietary",
    "repository-owned",
}


def write_quality_report(report: QualityReport, output_path: str) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report.as_dict(), indent=2), encoding="utf-8")
    return path


def repository_family(source_uri: str) -> str:
    value = str(source_uri).strip().lower()
    if "/" in value:
        parts = [part for part in value.replace("\\", "/").split("/") if part]
        if len(parts) >= 2:
            return "/".join(parts[-2:])
    return value or "unattributed"


def assign_reproducible_split(source_uri: str, seed: int = 42) -> str:
    family = repository_family(source_uri)
    digest = sha256(f"{seed}:{family}".encode("utf-8")).hexdigest()
    bucket = int(digest[:8], 16) % 10
    return "train" if bucket < 8 else ("validation" if bucket == 8 else "test")


def validate_dataset_jsonl(input_path: str, output_report_path: str) -> dict:
    source = Path(input_path)
    records = []
    malformed_count = 0

    for line in source.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            malformed_count += 1
            continue

        license_source = str(record.get("license", record.get("license_source", ""))).strip().lower()
        source_uri = str(record.get("source", record.get("source_uri", ""))).strip()
        records.append({
            "record_id": str(record.get("task_id", record.get("record_id", ""))),
            "source_uri": source_uri,
            "license_source": "" if license_source in _PLACEHOLDER_LICENSE_MARKERS else license_source,
            "content": json.dumps(record, sort_keys=True, ensure_ascii=False),
            "benchmark_contamination": bool(record.get("benchmark_contamination", False)),
        })

    report = build_quality_report(records)
    write_quality_report(report, output_report_path)

    leakage_groups: dict[str, set[str]] = {}
    for record in records:
        family = repository_family(record["source_uri"])
        split = assign_reproducible_split(record["source_uri"])
        leakage_groups.setdefault(family, set()).add(split)

    return {
        "accepted": report.accepted and malformed_count == 0,
        "malformed_count": malformed_count,
        "record_count": len(records),
        "duplicate_count": report.duplicate_count,
        "contamination_count": report.contamination_count,
        "missing_provenance_count": report.missing_provenance_count,
        "splits": {family: sorted(splits) for family, splits in leakage_groups.items()},
        "quality_report": str(output_report_path),
    }
