from dataclasses import dataclass

from iterexa.data.result import ResultBundle


@dataclass(frozen=True)
class GateEvaluation:
    passed: bool
    details: dict

    def as_dict(self) -> dict:
        return {"passed": self.passed, "details": self.details}


def evaluate_mvp_gates(result: ResultBundle) -> GateEvaluation:
    metrics = result.metrics or {}
    tool_calls = int(metrics.get("tool_calls", 0))
    policy_violations = int(metrics.get("policy_violations", 0))
    valid_tool_calls = max(tool_calls - policy_violations, 0)
    tool_validity = 1.0 if tool_calls == 0 else valid_tool_calls / tool_calls

    verification_complete = bool(
        result.status == "accepted"
        and result.verification.accepted
        and result.verification.patch_valid
        and result.verification.hidden_tests_passed
    )
    regression_gate = bool(result.verification.regression_tests_passed)
    security_gate = bool(
        policy_violations == 0
        and result.verification.security_passed
        and not result.verification.security_blocking_rule_ids
    )
    tool_gate = tool_validity >= 0.99

    details = {
        "tool_validity_ratio": tool_validity,
        "tool_validity_gate": tool_gate,
        "accepted_patch_verification_gate": verification_complete,
        "regression_gate": regression_gate,
        "security_gate": security_gate,
        "security_passed": result.verification.security_passed,
        "security_blocking_rule_ids": list(result.verification.security_blocking_rule_ids),
        "policy_violations": policy_violations,
    }

    passed = all([tool_gate, verification_complete, regression_gate, security_gate])
    return GateEvaluation(passed=passed, details=details)
