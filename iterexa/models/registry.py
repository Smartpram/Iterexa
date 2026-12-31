import os
from dataclasses import dataclass


_PLACEHOLDER_MARKERS = {"PIN_EXACT_REVISION", "CHECKPOINT_REPOSITORY", "REQUIRED"}


@dataclass(frozen=True)
class ModelManifest:
    family: str
    checkpoint: str
    revision: str
    tokenizer_revision: str
    license_source: str
    accepted_terms_record: str
    adapter_revision: str | None = None
    dataset_name: str | None = None
    dataset_revision: str | None = None
    runtime_image_digest: str | None = None
    tool_revision: str | None = None
    dependency_lock_sha256: str | None = None
    benchmark_version: str | None = None


def build_reference_model(
    *,
    family: str | None = None,
    checkpoint: str | None = None,
    revision: str | None = None,
    tokenizer_revision: str | None = None,
    license_source: str | None = None,
    accepted_terms_record: str | None = None,
    adapter_revision: str | None = None,
    dataset_name: str | None = None,
    dataset_revision: str | None = None,
    runtime_image_digest: str | None = None,
    tool_revision: str | None = None,
    dependency_lock_sha256: str | None = None,
    benchmark_version: str | None = None,
    repository_root: str | None = None,
) -> ModelManifest:
    # repository_root belongs to the task, not necessarily the running tool.
    # Keep it for API compatibility; provenance must be supplied explicitly.
    manifest = ModelManifest(
        family=family or os.getenv("ITEREXA_MODEL_FAMILY", ""),
        checkpoint=checkpoint or os.getenv("ITEREXA_MODEL_CHECKPOINT", ""),
        revision=revision or os.getenv("ITEREXA_MODEL_REVISION", ""),
        tokenizer_revision=tokenizer_revision or os.getenv("ITEREXA_TOKENIZER_REVISION", ""),
        license_source=license_source or os.getenv("ITEREXA_MODEL_LICENSE_SOURCE", ""),
        accepted_terms_record=accepted_terms_record or os.getenv("ITEREXA_ACCEPTED_TERMS_RECORD", ""),
        adapter_revision=adapter_revision or os.getenv("ITEREXA_ADAPTER_REVISION"),
        dataset_name=dataset_name or os.getenv("ITEREXA_DATASET_NAME"),
        dataset_revision=dataset_revision or os.getenv("ITEREXA_DATASET_REVISION"),
        runtime_image_digest=runtime_image_digest or os.getenv("ITEREXA_RUNTIME_IMAGE_DIGEST"),
        tool_revision=tool_revision or os.getenv("ITEREXA_TOOL_REVISION"),
        dependency_lock_sha256=(
            dependency_lock_sha256
            or os.getenv("ITEREXA_DEPENDENCY_LOCK_SHA256")
        ),
        benchmark_version=benchmark_version or os.getenv("ITEREXA_BENCHMARK_VERSION"),
    )

    required_fields = {
        "family": manifest.family,
        "checkpoint": manifest.checkpoint,
        "revision": manifest.revision,
        "tokenizer_revision": manifest.tokenizer_revision,
        "license_source": manifest.license_source,
        "accepted_terms_record": manifest.accepted_terms_record,
    }
    missing = [name for name, value in required_fields.items() if not value or value in _PLACEHOLDER_MARKERS]
    if missing:
        raise ValueError(
            "model provenance is incomplete; missing or placeholder fields: " + ", ".join(missing)
        )

    return manifest
