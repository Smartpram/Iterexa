import json
from pathlib import Path

from iterexa.data.quality import assign_reproducible_split


REQUIRED_FIELDS = ("messages", "source", "license", "task_id")


def validate_tool_dataset(path: str) -> dict:
    dataset_path = Path(path)
    if not dataset_path.exists():
        return {"valid": False, "error": f"dataset not found: {path}"}

    records = []
    errors = []
    seen_ids = set()

    for line_number, line in enumerate(dataset_path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"line {line_number}: invalid JSON: {exc.msg}")
            continue

        missing = [field for field in REQUIRED_FIELDS if not record.get(field)]
        if missing:
            errors.append(f"line {line_number}: missing {', '.join(missing)}")
            continue

        task_id = str(record["task_id"])
        if task_id in seen_ids:
            errors.append(f"line {line_number}: duplicate task_id {task_id}")
        seen_ids.add(task_id)

        messages = record["messages"]
        if not isinstance(messages, list) or not messages:
            errors.append(f"line {line_number}: messages must be a non-empty list")
            continue

        if not any(message.get("role") == "assistant" for message in messages if isinstance(message, dict)):
            errors.append(f"line {line_number}: assistant message is required")

        records.append(record)

    return {
        "valid": not errors,
        "record_count": len(records),
        "errors": errors,
    }


def build_verified_tool_dataset(input_path: str, output_path: str, seed: int = 42) -> dict:
    source = Path(input_path)
    target = Path(output_path)
    if not source.exists():
        raise FileNotFoundError(f"dataset not found: {input_path}")

    records = []
    errors = []
    for line_number, line in enumerate(source.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"line {line_number}: invalid JSON: {exc.msg}")
            continue

        missing = [field for field in REQUIRED_FIELDS if not record.get(field)]
        if missing:
            errors.append(f"line {line_number}: missing {', '.join(missing)}")
            continue

        license_source = str(record["license"]).strip().lower()
        if license_source in {"", "unknown", "tbd", "required", "repository-owned", "proprietary"}:
            errors.append(f"line {line_number}: license is missing or placeholder")
            continue

        enriched = dict(record)
        enriched["split"] = assign_reproducible_split(str(record["source"]), seed=seed)
        enriched["benchmark_contamination"] = bool(record.get("benchmark_contamination", False))
        records.append(enriched)

    if errors:
        raise ValueError("verified tool dataset rejected: " + "; ".join(errors))

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("".join(json.dumps(record, sort_keys=True) + "\n" for record in records), encoding="utf-8")
    return {
        "valid": True,
        "record_count": len(records),
        "split_counts": {
            split: sum(record["split"] == split for record in records)
            for split in ("train", "validation", "test")
        },
        "output_path": str(target),
    }
