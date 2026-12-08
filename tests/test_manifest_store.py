import json

import pytest

from iterexa.data.result import PatchSummary, ResultBundle, VerificationSummary
from iterexa.models.manifest_store import write_run_manifest
from iterexa.models.registry import build_reference_model


def test_write_run_manifest_persists_reference_metadata(tmp_path):
    result = ResultBundle(
        task_id="task-manifest-1",
        status="accepted",
        trajectory_path=".trajectories/task-manifest-1.json",
        verification=VerificationSummary(
            accepted=True,
            hidden_tests_passed=True,
            regression_tests_passed=True,
            patch_valid=True,
            details="all checks passed",
            acceptance_attempts_total=4,
            acceptance_backoff_seconds_total=7,
        ),
        patch=PatchSummary(unified_diff="diff --git a/x b/x\n", files_changed_estimate=1),
        metrics={"tool_calls": 20, "policy_violations": 0},
        gates={"passed": True, "details": {"source": "precomputed"}},
    )

    model = build_reference_model(
        family="gemma",
        checkpoint="google/gemma-3-27b-it",
        revision="0123456789abcdef",
        tokenizer_revision="abcdef0123456789",
        license_source="https://example.test/model-license",
        accepted_terms_record="terms-record-v1.json",
    )
    path = write_run_manifest(model=model, result=result, output_dir=str(tmp_path))
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload["model"]["checkpoint"] == "google/gemma-3-27b-it"
    assert payload["evaluation"]["status"] == "accepted"
    assert payload["evaluation"]["verification"]["acceptance_attempts_total"] == 4
    assert payload["evaluation"]["verification"]["acceptance_backoff_seconds_total"] == 7
    assert payload["evaluation"]["mvp_gates"]["passed"] is True
    assert payload["evaluation"]["mvp_gates"]["details"]["source"] == "precomputed"
    assert payload["provenance"]["accepted_terms_record"] == "terms-record-v1.json"
    assert payload["model"]["revision"] == "0123456789abcdef"
    assert payload["model"]["tokenizer_revision"] == "abcdef0123456789"
    assert payload["model"]["license_source"] == "https://example.test/model-license"


def test_build_reference_model_rejects_placeholder_provenance():
    with pytest.raises(ValueError, match="model provenance is incomplete"):
        build_reference_model(
            family="gemma",
            checkpoint="google/gemma-3-27b-it",
            revision="PIN_EXACT_REVISION",
            tokenizer_revision="PIN_EXACT_REVISION",
            license_source="CHECKPOINT_REPOSITORY",
            accepted_terms_record="REQUIRED",
        )


def test_build_reference_model_rejects_missing_provenance():
    with pytest.raises(ValueError, match="model provenance is incomplete"):
        build_reference_model()


def test_write_run_manifest_rejects_placeholder_provenance(tmp_path):
    result = ResultBundle(
        task_id="task-manifest-invalid",
        status="accepted",
        trajectory_path=None,
        verification=VerificationSummary(True, True, True, True, "ok"),
        patch=PatchSummary("diff --git a/x b/x\n", 1),
    )
    from iterexa.models.registry import ModelManifest

    model = ModelManifest(
        family="gemma",
        checkpoint="google/gemma-3-27b-it",
        revision="PIN_EXACT_REVISION",
        tokenizer_revision="PIN_EXACT_REVISION",
        license_source="CHECKPOINT_REPOSITORY",
        accepted_terms_record="REQUIRED",
    )

    with pytest.raises(ValueError, match="model provenance is incomplete"):
        write_run_manifest(model=model, result=result, output_dir=str(tmp_path))
