import argparse
import json
from pathlib import Path

from iterexa.agent.orchestrator import TaskOrchestrator
from iterexa.agent.runtime import run_task, run_task_in_sandbox
from iterexa.data.result import PatchSummary, ResultBundle, VerificationSummary
from iterexa.evaluation.gates import evaluate_mvp_gates
from iterexa.observability.audit import JsonlAuditLogger
from iterexa.observability.validator import validate_event_stream
from iterexa.serving.promotion import persist_reference_run
from iterexa.sandbox.docker import DockerSandbox
from iterexa.verifier.report import VerificationReport


def _default_model_generate(_messages: list[dict]) -> dict:
    # Safe default for MVP smoke runs: request verification immediately.
    return {"tool": "task.finish", "arguments": {}}


def _default_verify() -> VerificationReport:
    return VerificationReport(
        accepted=True,
        hidden_tests_passed=True,
        regression_tests_passed=True,
        patch_valid=True,
        details="default CLI smoke verifier (replace with executable hidden/regression verification)",
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run one Iterexa MVP task payload")
    parser.add_argument("--task", required=False, help="Path to task payload JSON")
    parser.add_argument("--repo", required=False, help="Repository root path for local mode tool execution")
    parser.add_argument(
        "--mode",
        choices=("local", "sandbox"),
        default="local",
        help="Execution mode: local dispatcher or Docker sandbox",
    )
    parser.add_argument(
        "--docker-image",
        default="iterexa-dev-sandbox:latest",
        help="Docker image to use when --mode sandbox",
    )
    parser.add_argument(
        "--trajectory-root",
        default=".trajectories",
        help="Directory where trajectory JSON is written",
    )
    parser.add_argument(
        "--write-manifest",
        action="store_true",
        help="Persist a reference-model run manifest under --manifest-root",
    )
    parser.add_argument(
        "--manifest-root",
        default=".model_registry",
        help="Directory where model run manifests are written",
    )
    parser.add_argument(
        "--audit-log",
        default=None,
        help="Optional JSONL file path for structured runtime events",
    )
    parser.add_argument(
        "--max-retries",
        type=int,
        default=0,
        help="Number of retry attempts for transient runtime outcomes",
    )
    parser.add_argument(
        "--require-gates-pass",
        action="store_true",
        help="Exit non-zero when MVP production gates do not pass",
    )
    parser.add_argument(
        "--smoke-verify",
        action="store_true",
        help="Use default smoke verification instead of executing acceptance commands",
    )
    parser.add_argument(
        "--validate-audit-log",
        default=None,
        help="Validate an audit JSONL file against in-stream descriptor metadata",
    )
    parser.add_argument(
        "--strict-audit",
        action="store_true",
        help="Require chained events and a terminal event when validating the audit log",
    )
    return parser


def _validate_audit_log(
    path: str, *, require_terminal: bool = False, require_chain: bool = False
) -> tuple[dict, int]:
    audit_path = Path(path)
    if not audit_path.exists():
        return {"status": "audit_validation_error", "message": f"audit log not found: {path}"}, 4

    try:
        lines = audit_path.read_text(encoding="utf-8").splitlines()
        events = [json.loads(line) for line in lines if line.strip()]
    except json.JSONDecodeError as exc:
        return {
            "status": "audit_validation_error",
            "message": f"invalid JSON in audit log: {exc.msg}",
            "line": exc.lineno,
        }, 4

    errors = validate_event_stream(events, require_terminal=require_terminal, require_chain=require_chain)
    if errors:
        return {
            "status": "audit_invalid",
            "error_count": len(errors),
            "errors": errors,
        }, 3

    return {
        "status": "audit_valid",
        "event_count": len(events),
    }, 0


def _result_bundle_from_runtime_result(result: dict) -> ResultBundle:
    bundle = result["bundle"]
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
            acceptance_attempts_total=int(verification.get("acceptance_attempts_total", 0)),
            acceptance_backoff_seconds_total=int(verification.get("acceptance_backoff_seconds_total", 0)),
            security_passed=bool(verification.get("security_passed", True)),
            security_blocking_rule_ids=tuple(verification.get("security_blocking_rule_ids", ())) ,
            security_findings=tuple(verification.get("security_findings", ())),
        ),
        patch=PatchSummary(
            unified_diff=patch["unified_diff"],
            files_changed_estimate=patch["files_changed_estimate"],
        ),
        metrics=bundle.get("metrics"),
        approval_decisions=tuple(bundle.get("approval_decisions", ())),
    )


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.validate_audit_log:
        response, exit_code = _validate_audit_log(
            args.validate_audit_log, require_terminal=args.strict_audit, require_chain=args.strict_audit
        )
        print(json.dumps(response))
        return exit_code

    if not args.task:
        raise ValueError("--task is required unless --validate-audit-log is used")

    if args.mode == "local" and not args.repo:
        raise ValueError("--repo is required in local mode")

    payload = json.loads(Path(args.task).read_text(encoding="utf-8"))
    audit_logger = JsonlAuditLogger(args.audit_log) if args.audit_log else None
    emit_event = audit_logger.emit if audit_logger is not None else None

    def _run_once(task_payload: dict) -> dict:
        if args.mode == "sandbox":
            sandbox = DockerSandbox(image=args.docker_image)
            return run_task_in_sandbox(
                task_payload=task_payload,
                model_generate=_default_model_generate,
                sandbox=sandbox,
                trajectory_root=args.trajectory_root,
                emit_event=emit_event,
            )

        return run_task(
            task_payload=task_payload,
            model_generate=_default_model_generate,
            verify=_default_verify if args.smoke_verify else None,
            repository_root=args.repo,
            trajectory_root=args.trajectory_root,
            emit_event=emit_event,
        )

    result = TaskOrchestrator(
        _run_once,
        max_retries=args.max_retries,
        emit_event=emit_event,
    ).run(payload)

    response = {
        "status": result.get("status", "runtime_error"),
        "trajectory_path": result.get("trajectory_path"),
        "attempt": result.get("attempt"),
    }
    exit_code = 0 if result.get("status") == "accepted" else 1

    if "bundle" in result:
        typed_bundle = _result_bundle_from_runtime_result(result)
        gates = evaluate_mvp_gates(typed_bundle).as_dict()
        response["mvp_gates"] = gates
        if args.require_gates_pass and not gates["passed"]:
            exit_code = 2

    if args.write_manifest:
        bundle = _result_bundle_from_runtime_result(result)
        manifest_path = persist_reference_run(
            result=bundle,
            output_dir=args.manifest_root,
            repository_root=args.repo,
        )
        response["manifest_path"] = str(manifest_path)

    if args.strict_audit:
        if not args.audit_log:
            response = {
                "status": "audit_validation_error",
                "message": "--strict-audit requires --audit-log",
            }
            print(json.dumps(response))
            return 4

        audit_response, audit_exit_code = _validate_audit_log(
            args.audit_log, require_terminal=True, require_chain=True
        )
        response["audit_validation"] = audit_response
        if audit_exit_code != 0:
            response["status"] = "audit_invalid"
            print(json.dumps(response))
            return 5

    print(json.dumps(response))
    return exit_code
