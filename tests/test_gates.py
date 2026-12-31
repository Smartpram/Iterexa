from iterexa.data.result import PatchSummary, ResultBundle, VerificationSummary
from iterexa.evaluation.gates import evaluate_mvp_gates
from dataclasses import replace

import pytest


def test_evaluate_mvp_gates_passes_for_clean_accepted_result():
    result = ResultBundle(
        task_id="t1",
        status="accepted",
        trajectory_path=None,
        verification=VerificationSummary(
            accepted=True,
            hidden_tests_passed=True,
            regression_tests_passed=True,
            patch_valid=True,
            details="ok",
        ),
        patch=PatchSummary(unified_diff="diff --git a/x b/x\n", files_changed_estimate=1),
        metrics={"tool_calls": 100, "policy_violations": 0},
    )

    gates = evaluate_mvp_gates(result)

    assert gates.passed is True
    assert gates.details["tool_validity_gate"] is True


def test_evaluate_mvp_gates_fails_when_policy_violations_present():
    result = ResultBundle(
        task_id="t2",
        status="accepted",
        trajectory_path=None,
        verification=VerificationSummary(
            accepted=True,
            hidden_tests_passed=True,
            regression_tests_passed=True,
            patch_valid=True,
            details="ok",
        ),
        patch=PatchSummary(unified_diff="", files_changed_estimate=0),
        metrics={"tool_calls": 10, "policy_violations": 1},
    )

    gates = evaluate_mvp_gates(result)

    assert gates.passed is False
    assert gates.details["security_gate"] is False


def test_evaluate_mvp_gates_fails_when_patch_security_scan_failed():
    result = ResultBundle(
        task_id="t3",
        status="accepted",
        trajectory_path=None,
        verification=VerificationSummary(
            accepted=True,
            hidden_tests_passed=True,
            regression_tests_passed=True,
            patch_valid=True,
            details="inconsistent upstream result",
            security_passed=False,
            security_blocking_rule_ids=("SEC-PY-003",),
        ),
        patch=PatchSummary(unified_diff="diff --git a/x b/x\n", files_changed_estimate=1),
        metrics={"tool_calls": 10, "policy_violations": 0},
    )

    gates = evaluate_mvp_gates(result)

    assert gates.passed is False
    assert gates.details["security_gate"] is False
    assert gates.details["security_passed"] is False
    assert gates.details["security_blocking_rule_ids"] == ["SEC-PY-003"]


@pytest.mark.parametrize("case", ["status", "hidden", "blocking_rules"])
def test_evaluate_mvp_gates_rejects_inconsistent_verification(case):
    verification = VerificationSummary(True, True, True, True, "ok")
    if case == "hidden":
        verification = replace(verification, hidden_tests_passed=False)
    if case == "blocking_rules":
        verification = replace(verification, security_blocking_rule_ids=("SEC-PATCH-001",))
    result = ResultBundle(
        task_id="inconsistent-result",
        status="contained" if case == "status" else "accepted",
        trajectory_path=None,
        verification=verification,
        patch=PatchSummary("diff --git a/x b/x\n", 1),
        metrics={"tool_calls": 1, "policy_violations": 0},
    )

    assert evaluate_mvp_gates(result).passed is False
