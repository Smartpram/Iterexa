from collections.abc import Callable
from pathlib import Path

from iterexa.agent.orchestrator import TaskOrchestrator
from iterexa.agent.runtime import resume_task
from iterexa.data.result import PatchSummary, ResultBundle, VerificationSummary
from iterexa.evaluation.gates import evaluate_mvp_gates
from iterexa.observability.audit import JsonlAuditLogger
from iterexa.serving.promotion import persist_reference_run
from iterexa.sandbox.provider import SandboxProvider
from iterexa.serving.intake_api import post_task
from iterexa.verifier.report import VerificationReport
from iterexa.security_containment import EmergencyStop


class IntakeService:
    """Thin service layer over the intake API for transport adapters."""

    def __init__(
        self,
        *,
        model_generate: Callable[[list[dict]], dict],
        verify: Callable[[], VerificationReport],
        repository_root: str,
        trajectory_root: str = ".trajectories",
        sandbox_factory: Callable[[], SandboxProvider] | None = None,
        audit_log_path: str | None = None,
        max_retries: int = 0,
        emergency_stop: EmergencyStop | None = None,
    ):
        self.model_generate = model_generate
        self.verify = verify
        self.repository_root = repository_root
        self.trajectory_root = trajectory_root
        self.sandbox_factory = sandbox_factory
        self.audit_logger = JsonlAuditLogger(audit_log_path) if audit_log_path else None
        self.max_retries = max_retries
        self.emergency_stop = emergency_stop

    def submit(self, request: dict, mode: str = "local") -> ResultBundle:
        emit_event = self.audit_logger.emit if self.audit_logger is not None else None

        def _run_once(payload: dict) -> dict:
            return post_task(
                payload,
                model_generate=self.model_generate,
                verify=self.verify,
                repository_root=self.repository_root,
                trajectory_root=self.trajectory_root,
                mode=mode,
                sandbox_factory=self.sandbox_factory,
                emit_event=emit_event,
                emergency_stop=self.emergency_stop,
            )

        response = TaskOrchestrator(
            _run_once,
            max_retries=self.max_retries,
            emit_event=emit_event,
        ).run(request)
        bundle = response.get("bundle")
        if not isinstance(bundle, dict):
            task_id = response.get("task_id") or request.get("task", {}).get("task_id", "unknown-task")
            bundle = {
                "task_id": task_id,
                "status": response.get("status", "runtime_error"),
                "trajectory_path": response.get("trajectory_path"),
                "verification": {
                    "accepted": False,
                    "hidden_tests_passed": False,
                    "regression_tests_passed": False,
                    "patch_valid": False,
                    "details": response.get("error", "runtime error"),
                },
                "patch": {"unified_diff": "", "files_changed_estimate": 0},
            }

        verification = bundle["verification"]
        patch = bundle["patch"]

        result_bundle = ResultBundle(
            task_id=bundle["task_id"],
            status=bundle["status"],
            trajectory_path=bundle["trajectory_path"],
            verification=VerificationSummary(
                accepted=verification["accepted"],
                hidden_tests_passed=verification["hidden_tests_passed"],
                regression_tests_passed=verification["regression_tests_passed"],
                patch_valid=verification["patch_valid"],
                details=verification["details"],
                acceptance_attempts_total=int(verification.get("acceptance_attempts_total", 0)),
                acceptance_backoff_seconds_total=int(verification.get("acceptance_backoff_seconds_total", 0)),
                security_passed=bool(verification.get("security_passed", True)),
                security_blocking_rule_ids=tuple(verification.get("security_blocking_rule_ids", ())),
                security_findings=tuple(verification.get("security_findings", ())),
            ),
            patch=PatchSummary(
                unified_diff=patch["unified_diff"],
                files_changed_estimate=patch["files_changed_estimate"],
            ),
            metrics=bundle.get("metrics"),
            approval_decisions=tuple(bundle.get("approval_decisions", ())),
        )

        gates = evaluate_mvp_gates(result_bundle).as_dict()
        return ResultBundle(
            task_id=result_bundle.task_id,
            status=result_bundle.status,
            trajectory_path=result_bundle.trajectory_path,
            verification=result_bundle.verification,
            patch=result_bundle.patch,
            metrics=result_bundle.metrics,
            gates=gates,
            approval_decisions=result_bundle.approval_decisions,
        )

    def submit_and_persist_manifest(
        self,
        request: dict,
        mode: str = "local",
        manifest_root: str = ".model_registry",
    ) -> tuple[ResultBundle, Path]:
        result = self.submit(request=request, mode=mode)
        manifest_path = persist_reference_run(
            result=result,
            output_dir=manifest_root,
            repository_root=self.repository_root,
        )
        return result, manifest_path

    def resume(self, request: dict, mode: str = "local") -> ResultBundle:
        """Resume a locally paused task; sandbox tasks cannot resume after destruction."""
        if mode != "local":
            raise ValueError("only local paused tasks can be resumed")
        task_payload = request.get("task") if isinstance(request, dict) else None
        if not isinstance(task_payload, dict):
            raise ValueError("request.task must be an object")
        response = resume_task(
            task_payload=task_payload,
            model_generate=self.model_generate,
            verify=self.verify,
            repository_root=self.repository_root,
            trajectory_root=self.trajectory_root,
            emit_event=self.audit_logger.emit if self.audit_logger is not None else None,
            emergency_stop=self.emergency_stop,
        )
        bundle = response["bundle"]
        verification = bundle["verification"]
        patch = bundle["patch"]
        return ResultBundle(
            task_id=bundle["task_id"],
            status=bundle["status"],
            trajectory_path=bundle["trajectory_path"],
            verification=VerificationSummary(
                accepted=verification["accepted"],
                hidden_tests_passed=verification["hidden_tests_passed"],
                regression_tests_passed=verification["regression_tests_passed"],
                patch_valid=verification["patch_valid"],
                details=verification["details"],
                security_passed=bool(verification.get("security_passed", True)),
                security_blocking_rule_ids=tuple(verification.get("security_blocking_rule_ids", ())),
                security_findings=tuple(verification.get("security_findings", ())),
            ),
            patch=PatchSummary(
                unified_diff=patch["unified_diff"],
                files_changed_estimate=patch["files_changed_estimate"],
            ),
            metrics=bundle.get("metrics"),
            approval_decisions=tuple(bundle.get("approval_decisions", ())),
            gates=evaluate_mvp_gates(
                ResultBundle(
                    task_id=bundle["task_id"],
                    status=bundle["status"],
                    trajectory_path=bundle["trajectory_path"],
                    verification=VerificationSummary(
                        accepted=verification["accepted"],
                        hidden_tests_passed=verification["hidden_tests_passed"],
                        regression_tests_passed=verification["regression_tests_passed"],
                        patch_valid=verification["patch_valid"],
                        details=verification["details"],
                        security_passed=bool(verification.get("security_passed", True)),
                        security_blocking_rule_ids=tuple(verification.get("security_blocking_rule_ids", ())),
                        security_findings=tuple(verification.get("security_findings", ())),
                    ),
                    patch=PatchSummary(
                        unified_diff=patch["unified_diff"],
                        files_changed_estimate=patch["files_changed_estimate"],
                    ),
                    metrics=bundle.get("metrics"),
                )
            ).as_dict(),
        )
