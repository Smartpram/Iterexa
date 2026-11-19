import json

from iterexa.data.result import PatchSummary, ResultBundle, VerificationSummary
from iterexa.models.manifest_store import write_run_manifest
from iterexa.models.registry import REFERENCE_MODEL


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

    path = write_run_manifest(model=REFERENCE_MODEL, result=result, output_dir=str(tmp_path))
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload["model"]["checkpoint"] == "google/gemma-3-27b-it"
    assert payload["evaluation"]["status"] == "accepted"
    assert payload["evaluation"]["verification"]["acceptance_attempts_total"] == 4
    assert payload["evaluation"]["verification"]["acceptance_backoff_seconds_total"] == 7
    assert payload["evaluation"]["mvp_gates"]["passed"] is True
    assert payload["evaluation"]["mvp_gates"]["details"]["source"] == "precomputed"
    assert payload["provenance"]["accepted_terms_record"] == "REQUIRED"
