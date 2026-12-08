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


def build_reference_model(
    *,
    family: str | None = None,
    checkpoint: str | None = None,
    revision: str | None = None,
    tokenizer_revision: str | None = None,
    license_source: str | None = None,
    accepted_terms_record: str | None = None,
) -> ModelManifest:
    manifest = ModelManifest(
        family=family or os.getenv("ITEREXA_MODEL_FAMILY", ""),
        checkpoint=checkpoint or os.getenv("ITEREXA_MODEL_CHECKPOINT", ""),
        revision=revision or os.getenv("ITEREXA_MODEL_REVISION", ""),
        tokenizer_revision=tokenizer_revision or os.getenv("ITEREXA_TOKENIZER_REVISION", ""),
        license_source=license_source or os.getenv("ITEREXA_MODEL_LICENSE_SOURCE", ""),
        accepted_terms_record=accepted_terms_record or os.getenv("ITEREXA_ACCEPTED_TERMS_RECORD", ""),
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
