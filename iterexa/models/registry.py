from dataclasses import dataclass


@dataclass(frozen=True)
class ModelManifest:
    family: str
    checkpoint: str
    revision: str
    tokenizer_revision: str
    license_source: str
    accepted_terms_record: str


REFERENCE_MODEL = ModelManifest(
    family="gemma",
    checkpoint="google/gemma-3-27b-it",
    revision="PIN_EXACT_REVISION",
    tokenizer_revision="PIN_EXACT_REVISION",
    license_source="CHECKPOINT_REPOSITORY",
    accepted_terms_record="REQUIRED",
)
