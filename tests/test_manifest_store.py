import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from iterexa.data.result import PatchSummary, ResultBundle, VerificationSummary
from iterexa.models.manifest_store import write_run_manifest
from iterexa.models import registry
from iterexa.models.registry import build_reference_model
from iterexa.serving.promotion import persist_reference_run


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
    assert payload["manifest_schema_version"] == 2
    assert payload["security"]["approval_decisions"] == []
    assert payload["provenance"]["supply_chain"]["complete"] is False
    assert "adapter_revision" in payload["provenance"]["supply_chain"]["missing_fields"]
    assert payload["evaluation"]["supply_chain_gate"] is False
    assert payload["evaluation"]["promotion_eligible"] is False


def test_write_run_manifest_records_complete_supply_chain_provenance(tmp_path):
    result = ResultBundle(
        task_id="task-manifest-provenance",
        status="accepted",
        trajectory_path=None,
        verification=VerificationSummary(True, True, True, True, "ok"),
        patch=PatchSummary("diff --git a/x b/x\n", 1),
    )
    model = build_reference_model(
        family="gemma",
        checkpoint="google/gemma-3-27b-it",
        revision="0123456789abcdef",
        tokenizer_revision="abcdef0123456789",
        license_source="https://example.test/model-license",
        accepted_terms_record="terms-record-v1.json",
        adapter_revision="adapter-sha256:abc123",
        dataset_name="verified-tool-sft",
        dataset_revision="dataset-sha256:def456",
        runtime_image_digest="sha256:" + "0" * 64,
        tool_revision="git:1234567890abcdef",
        dependency_lock_sha256="f" * 64,
        benchmark_version="tool-smoke-v1",
    )

    path = write_run_manifest(model=model, result=result, output_dir=str(tmp_path))
    supply_chain = json.loads(path.read_text(encoding="utf-8"))["provenance"]["supply_chain"]

    assert supply_chain["complete"] is True
    assert supply_chain["missing_fields"] == []
    assert supply_chain["invalid_fields"] == []
    assert supply_chain["evidence"]["dataset_name"] == "verified-tool-sft"
    evaluation = json.loads(path.read_text(encoding="utf-8"))["evaluation"]
    assert evaluation["supply_chain_gate"] is True
    assert evaluation["promotion_eligible"] is True


@pytest.fixture
def complete_manifest_model():
    return build_reference_model(
        family="gemma",
        checkpoint="checkpoint",
        revision="revision",
        tokenizer_revision="tokenizer",
        license_source="license",
        accepted_terms_record="terms",
        adapter_revision="adapter",
        dataset_name="dataset",
        dataset_revision="dataset-revision",
        runtime_image_digest="sha256:" + "0" * 64,
        tool_revision="git:explicit",
        dependency_lock_sha256="f" * 64,
        benchmark_version="benchmark",
    )


@pytest.mark.parametrize("supplied_gates", [False, True])
@pytest.mark.parametrize(
    ("status", "verification_changes", "metrics"),
    [
        ("rejected", {}, {}),
        ("accepted", {"accepted": False}, {}),
        ("accepted", {"patch_valid": False}, {}),
        ("accepted", {"security_passed": False}, {}),
        ("accepted", {"security_blocking_rule_ids": ("SEC-PATCH-001",)}, {}),
        ("accepted", {"hidden_tests_passed": False}, {}),
        ("accepted", {"regression_tests_passed": False}, {}),
        ("accepted", {}, {"tool_calls": 1, "policy_violations": 1}),
    ],
)
def test_promotion_rejects_unsafe_result_despite_passing_gates(
    tmp_path, complete_manifest_model, supplied_gates, status, verification_changes, metrics
):
    finding = {"rule_id": "SEC-PATCH-001", "message": "preserved evidence"}
    verification = replace(
        VerificationSummary(True, True, True, True, "verification evidence"),
        security_findings=(finding,),
        **verification_changes,
    )
    gates = {"passed": True, "details": {"source": "precomputed"}} if supplied_gates else None
    result = ResultBundle(
        task_id="unsafe-result",
        status=status,
        trajectory_path=None,
        verification=verification,
        patch=PatchSummary("diff --git a/x b/x\n", 1),
        metrics=metrics,
        gates=gates,
    )

    path = write_run_manifest(model=complete_manifest_model, result=result, output_dir=str(tmp_path))
    payload = json.loads(path.read_text(encoding="utf-8"))

    assert payload["evaluation"]["supply_chain_gate"] is True
    assert payload["evaluation"]["promotion_eligible"] is False
    assert payload["evaluation"]["status"] == status
    assert payload["evaluation"]["verification"]["details"] == "verification evidence"
    assert payload["security"]["passed"] == verification.security_passed
    assert payload["security"]["blocking_rule_ids"] == list(verification.security_blocking_rule_ids)
    assert payload["security"]["findings"] == [finding]
    if supplied_gates:
        assert payload["evaluation"]["mvp_gates"] == gates


@pytest.mark.parametrize("supplied_passed", [True, False, "true"])
def test_promotion_requires_passing_supplied_and_independent_gates(
    tmp_path, complete_manifest_model, supplied_passed
):
    gates = {"passed": supplied_passed, "details": {"source": "precomputed"}}
    result = ResultBundle(
        task_id="safe-result",
        status="accepted",
        trajectory_path=None,
        verification=VerificationSummary(True, True, True, True, "ok"),
        patch=PatchSummary("diff --git a/x b/x\n", 1),
        metrics={"tool_calls": 1, "policy_violations": 0},
        gates=gates,
    )

    path = write_run_manifest(model=complete_manifest_model, result=result, output_dir=str(tmp_path))
    evaluation = json.loads(path.read_text(encoding="utf-8"))["evaluation"]

    assert evaluation["mvp_gates"] == gates
    assert evaluation["promotion_eligible"] is (supplied_passed is True)


def test_write_run_manifest_marks_malformed_digests_incomplete(tmp_path):
    result = ResultBundle(
        task_id="task-manifest-bad-digest",
        status="accepted",
        trajectory_path=None,
        verification=VerificationSummary(True, True, True, True, "ok"),
        patch=PatchSummary("diff --git a/x b/x\n", 1),
    )
    model = build_reference_model(
        family="gemma",
        checkpoint="google/gemma-3-27b-it",
        revision="0123456789abcdef",
        tokenizer_revision="abcdef0123456789",
        license_source="https://example.test/model-license",
        accepted_terms_record="terms-record-v1.json",
        adapter_revision="adapter-v1",
        dataset_name="dataset-v1",
        dataset_revision="dataset-v1-revision",
        runtime_image_digest="latest",
        tool_revision="tool-v1",
        dependency_lock_sha256="not-a-digest",
        benchmark_version="benchmark-v1",
    )

    path = write_run_manifest(model=model, result=result, output_dir=str(tmp_path))
    supply_chain = json.loads(path.read_text(encoding="utf-8"))["provenance"]["supply_chain"]

    assert supply_chain["complete"] is False
    assert set(supply_chain["invalid_fields"]) == {"runtime_image_digest", "dependency_lock_sha256"}
    assert json.loads(path.read_text(encoding="utf-8"))["evaluation"]["promotion_eligible"] is False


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


@pytest.mark.parametrize("lock_name", ["uv.lock", "poetry.lock", "Pipfile.lock", "requirements.lock"])
def test_build_reference_model_does_not_infer_task_repository_provenance(tmp_path, monkeypatch, lock_name):
    monkeypatch.delenv("ITEREXA_TOOL_REVISION", raising=False)
    monkeypatch.delenv("ITEREXA_DEPENDENCY_LOCK_SHA256", raising=False)
    (tmp_path / lock_name).write_text("package==1.0\n", encoding="utf-8")
    git_dir = tmp_path / ".git"
    git_dir.mkdir()
    (git_dir / "HEAD").write_text("a" * 40 + "\n", encoding="utf-8")
    git_calls = []

    class GitResult:
        returncode = 0
        stdout = "a" * 40 + "\n"

    def fake_git(*args, **kwargs):
        git_calls.append((args, kwargs))
        return GitResult()

    monkeypatch.setattr(subprocess, "run", fake_git)
    model = build_reference_model(
        family="gemma",
        checkpoint="google/gemma-3-27b-it",
        revision="0123456789abcdef",
        tokenizer_revision="abcdef0123456789",
        license_source="https://example.test/model-license",
        accepted_terms_record="terms-record-v1.json",
        repository_root=str(tmp_path),
    )

    assert model.tool_revision is None
    assert model.dependency_lock_sha256 is None
    assert git_calls == []


def test_build_reference_model_does_not_infer_from_source_checkout(monkeypatch):
    monkeypatch.delenv("ITEREXA_TOOL_REVISION", raising=False)
    monkeypatch.delenv("ITEREXA_DEPENDENCY_LOCK_SHA256", raising=False)

    class GitResult:
        returncode = 0
        stdout = "b" * 40 + "\n"

    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: GitResult())
    model = build_reference_model(
        family="gemma",
        checkpoint="checkpoint",
        revision="revision",
        tokenizer_revision="tokenizer",
        license_source="license",
        accepted_terms_record="terms",
        repository_root=str(Path(registry.__file__).resolve().parents[2]),
    )

    # Even the source checkout may contain modified code or differ from loaded code.
    assert model.tool_revision is None
    assert model.dependency_lock_sha256 is None


@pytest.mark.parametrize(
    ("tool_argument", "lock_argument", "expected_tool", "expected_lock"),
    [
        (None, None, "git:environment", "e" * 64),
        ("git:argument", None, "git:argument", "e" * 64),
        (None, "f" * 64, "git:environment", "f" * 64),
        ("git:argument", "f" * 64, "git:argument", "f" * 64),
    ],
)
def test_build_reference_model_honors_explicit_provenance(
    tmp_path, monkeypatch, tool_argument, lock_argument, expected_tool, expected_lock
):
    monkeypatch.setenv("ITEREXA_TOOL_REVISION", "git:environment")
    monkeypatch.setenv("ITEREXA_DEPENDENCY_LOCK_SHA256", "e" * 64)
    (tmp_path / "requirements.lock").write_text("task-only dependency\n", encoding="utf-8")

    class GitResult:
        returncode = 0
        stdout = "c" * 40 + "\n"

    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: GitResult())
    model = build_reference_model(
        family="gemma",
        checkpoint="checkpoint",
        revision="revision",
        tokenizer_revision="tokenizer",
        license_source="license",
        accepted_terms_record="terms",
        repository_root=str(tmp_path),
        tool_revision=tool_argument,
        dependency_lock_sha256=lock_argument,
    )

    assert model.tool_revision == expected_tool
    assert model.dependency_lock_sha256 == expected_lock


def test_persist_reference_run_requires_explicit_tool_provenance(tmp_path, monkeypatch):
    for name, value in {
        "ITEREXA_MODEL_FAMILY": "gemma",
        "ITEREXA_MODEL_CHECKPOINT": "checkpoint",
        "ITEREXA_MODEL_REVISION": "revision",
        "ITEREXA_TOKENIZER_REVISION": "tokenizer",
        "ITEREXA_MODEL_LICENSE_SOURCE": "license",
        "ITEREXA_ACCEPTED_TERMS_RECORD": "terms",
        "ITEREXA_ADAPTER_REVISION": "adapter",
        "ITEREXA_DATASET_NAME": "dataset",
        "ITEREXA_DATASET_REVISION": "dataset-revision",
        "ITEREXA_RUNTIME_IMAGE_DIGEST": "sha256:" + "0" * 64,
        "ITEREXA_BENCHMARK_VERSION": "benchmark",
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.delenv("ITEREXA_TOOL_REVISION", raising=False)
    monkeypatch.delenv("ITEREXA_DEPENDENCY_LOCK_SHA256", raising=False)
    task_repo = tmp_path / "task"
    task_repo.mkdir()
    (task_repo / "requirements.lock").write_text("task-only dependency\n", encoding="utf-8")

    class GitResult:
        returncode = 0
        stdout = "c" * 40 + "\n"

    monkeypatch.setattr(subprocess, "run", lambda *args, **kwargs: GitResult())
    result = ResultBundle(
        task_id="task-promotion",
        status="accepted",
        trajectory_path=None,
        verification=VerificationSummary(True, True, True, True, "ok"),
        patch=PatchSummary("diff --git a/x b/x\n", 1),
        gates={"passed": True},
    )
    path = persist_reference_run(result, str(tmp_path / "manifests"), str(task_repo))
    payload = json.loads(path.read_text(encoding="utf-8"))
    supply_chain = payload["provenance"]["supply_chain"]
    assert set(supply_chain["missing_fields"]) == {"tool_revision", "dependency_lock_sha256"}
    assert supply_chain["evidence"]["tool_revision"] is None
    assert supply_chain["evidence"]["dependency_lock_sha256"] is None
    assert payload["evaluation"]["promotion_eligible"] is False

    monkeypatch.setenv("ITEREXA_TOOL_REVISION", "git:explicit")
    monkeypatch.setenv("ITEREXA_DEPENDENCY_LOCK_SHA256", "d" * 64)
    path = persist_reference_run(result, str(tmp_path / "manifests"), str(task_repo))
    payload = json.loads(path.read_text(encoding="utf-8"))
    supply_chain = payload["provenance"]["supply_chain"]
    assert supply_chain["evidence"]["tool_revision"] == "git:explicit"
    assert supply_chain["evidence"]["dependency_lock_sha256"] == "d" * 64
    assert supply_chain["complete"] is True
    assert payload["evaluation"]["promotion_eligible"] is True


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
