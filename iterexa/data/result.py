from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class VerificationSummary:
    accepted: bool
    hidden_tests_passed: bool
    regression_tests_passed: bool
    patch_valid: bool
    details: str
    acceptance_attempts_total: int = 0
    acceptance_backoff_seconds_total: int = 0
    security_passed: bool = True
    security_blocking_rule_ids: tuple[str, ...] = ()
    security_findings: tuple[dict, ...] = ()


@dataclass(frozen=True)
class PatchSummary:
    unified_diff: str
    files_changed_estimate: int


@dataclass(frozen=True)
class ResultBundle:
    task_id: str
    status: str
    trajectory_path: str | None
    verification: VerificationSummary
    patch: PatchSummary
    metrics: dict | None = None
    gates: dict | None = None
    approval_decisions: tuple[dict, ...] = ()

    def as_dict(self) -> dict:
        return asdict(self)
