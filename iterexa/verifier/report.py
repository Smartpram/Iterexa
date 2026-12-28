from dataclasses import dataclass


@dataclass(frozen=True)
class VerificationReport:
    accepted: bool
    hidden_tests_passed: bool = False
    regression_tests_passed: bool = False
    patch_valid: bool = False
    security_passed: bool = True
    security_blocking_rule_ids: tuple[str, ...] = ()
    security_findings: tuple[dict, ...] = ()
    details: str = ""
    acceptance_attempts_total: int = 0
    acceptance_backoff_seconds_total: int = 0
