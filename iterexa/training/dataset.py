import json
from pathlib import Path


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
