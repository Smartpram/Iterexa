from dataclasses import dataclass


@dataclass(frozen=True)
class VerificationReport:
    accepted: bool
    hidden_tests_passed: bool = False
    regression_tests_passed: bool = False
    patch_valid: bool = False
    details: str = ""
