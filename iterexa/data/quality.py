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


def write_quality_report(report: QualityReport, output_path: str) -> Path:
    path = Path(output_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report.as_dict(), indent=2), encoding="utf-8")
    return path
