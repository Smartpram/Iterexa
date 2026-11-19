from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class VerificationSummary:
    accepted: bool
    hidden_tests_passed: bool
    regression_tests_passed: bool
    patch_valid: bool
    details: str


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

    def as_dict(self) -> dict:
        return asdict(self)
