from iterexa.data.result import PatchSummary, ResultBundle, VerificationSummary
from iterexa.evaluation.gates import evaluate_mvp_gates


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
