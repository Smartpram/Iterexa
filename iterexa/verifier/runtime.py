import time

from iterexa.security import scan_patch
from iterexa.verifier.report import VerificationReport


def _snapshot_problem(snapshot, diff_key: str, location: str) -> str | None:
    """Reject snapshots whose tracked diff or untracked inspection is unreliable."""
    if (not isinstance(snapshot, dict) or snapshot.get("status") != "ok"
            or type(snapshot.get("exit_code")) is not int or snapshot["exit_code"] != 0
            or snapshot.get("untracked_status") not in ("clean", "untracked")
            or not isinstance(snapshot.get(diff_key), str)):
        return f"unable to capture {location} patch"
    if snapshot["untracked_status"] == "untracked":
        return f"{location} contains untracked nonignored files"
    return None


def _capture_repository(dispatcher, task: dict):
    try:
        return dispatcher.execute({"tool": "repo.diff", "arguments": {}}, task)
    except Exception:
        return None


def _capture_sandbox(sandbox, sandbox_id: str):
    try:
        return sandbox.snapshot(sandbox_id)
    except Exception:
        return None


def verify_in_repository(dispatcher, task: dict) -> VerificationReport:
    """Run task acceptance commands through the local dispatcher."""
    if not task.get("acceptance_commands"):
        return VerificationReport(
            accepted=False,
            patch_valid=False,
            details="at least one acceptance command is required",
        )

    observation = dispatcher.execute({"tool": "test.run", "arguments": {"profile": "acceptance"}}, task)
    attempts_total = int(observation.get("attempts_total", 0))
    backoff_seconds_total = int(observation.get("backoff_seconds_total", 0))
    if observation.get("status") != "ok":
        exit_code = observation.get("exit_code")
        details = "acceptance failed"
        if exit_code is not None:
            details = f"acceptance failed (exit_code={exit_code})"
        return VerificationReport(
            accepted=False,
            patch_valid=False,
            details=details,
            acceptance_attempts_total=attempts_total,
            acceptance_backoff_seconds_total=backoff_seconds_total,
        )

    diff_observation = _capture_repository(dispatcher, task)
    problem = _snapshot_problem(diff_observation, "diff", "repository")
    if problem:
        return VerificationReport(
            accepted=False,
            patch_valid=False,
            security_passed=False,
            details=problem,
            acceptance_attempts_total=attempts_total,
            acceptance_backoff_seconds_total=backoff_seconds_total,
        )
    verified_diff = diff_observation["diff"]
    unified_diff = verified_diff.strip()
    patch_valid = bool(unified_diff)
    security = scan_patch(
        unified_diff,
        allowed_paths=task.get("allowed_paths"),
        forbidden_paths=task.get("forbidden_paths"),
    )

    if not patch_valid:
        return VerificationReport(
            accepted=False,
            hidden_tests_passed=True,
            regression_tests_passed=True,
            patch_valid=False,
            details="acceptance commands passed but no repository patch was produced",
            acceptance_attempts_total=attempts_total,
            acceptance_backoff_seconds_total=backoff_seconds_total,
        )

    hidden_passed = True
    for command in task.get("hidden_test_commands", []):
        observation = dispatcher.execute(
            {"tool": "shell.exec", "arguments": {"argv": ["/bin/sh", "-lc", command]}},
            task,
        )
        if observation.get("status") != "ok":
            hidden_passed = False
            break

    regression_passed = True
    for command in task.get("regression_test_commands", []):
        observation = dispatcher.execute(
            {"tool": "shell.exec", "arguments": {"argv": ["/bin/sh", "-lc", command]}},
            task,
        )
        if observation.get("status") != "ok":
            regression_passed = False
            break

    has_extra_verification = bool(task.get("hidden_test_commands", [])) or bool(task.get("regression_test_commands", []))
    if has_extra_verification and hidden_passed and regression_passed:
        diff_observation = _capture_repository(dispatcher, task)
        problem = _snapshot_problem(diff_observation, "diff", "repository")
        if problem:
            return VerificationReport(
                accepted=False,
                patch_valid=False,
                security_passed=False,
                details=problem,
                acceptance_attempts_total=attempts_total,
                acceptance_backoff_seconds_total=backoff_seconds_total,
            )
        if diff_observation["diff"] != verified_diff:
            # Report security findings for the final candidate, but never accept it
            # without rerunning the functional checks on that exact patch.
            final_security = scan_patch(
                diff_observation["diff"],
                allowed_paths=task.get("allowed_paths"),
                forbidden_paths=task.get("forbidden_paths"),
            )
            return VerificationReport(
                accepted=False,
                hidden_tests_passed=hidden_passed,
                regression_tests_passed=regression_passed,
                patch_valid=False,
                security_passed=False,
                security_blocking_rule_ids=tuple(final_security["blocking_rule_ids"]),
                security_findings=tuple(final_security["findings"]),
                details="repository patch changed after functional verification",
                acceptance_attempts_total=attempts_total,
                acceptance_backoff_seconds_total=backoff_seconds_total,
            )
    details = (
        "all configured verification commands passed"
        if has_extra_verification and hidden_passed and regression_passed
        else "acceptance commands passed" if hidden_passed and regression_passed
        else "configured hidden/regression verification failed"
    )

    if not security["passed"]:
        return VerificationReport(
            accepted=False,
            hidden_tests_passed=hidden_passed,
            regression_tests_passed=regression_passed,
            patch_valid=True,
            security_passed=False,
            security_blocking_rule_ids=tuple(security["blocking_rule_ids"]),
            security_findings=tuple(security["findings"]),
            details="independent security gate rejected the patch",
            acceptance_attempts_total=attempts_total,
            acceptance_backoff_seconds_total=backoff_seconds_total,
        )

    return VerificationReport(
        accepted=hidden_passed and regression_passed,
        hidden_tests_passed=hidden_passed,
        regression_tests_passed=regression_passed,
        patch_valid=True,
        security_passed=security["passed"],
        security_blocking_rule_ids=tuple(security["blocking_rule_ids"]),
        security_findings=tuple(security["findings"]),
        details=details,
        acceptance_attempts_total=attempts_total,
        acceptance_backoff_seconds_total=backoff_seconds_total,
    )


def verify_in_sandbox(sandbox, sandbox_id: str, task: dict) -> VerificationReport:
    """Run acceptance commands in the same isolated environment."""
    if not task.get("acceptance_commands"):
        return VerificationReport(
            accepted=False,
            patch_valid=False,
            details="at least one acceptance command is required",
        )

    timeout_seconds = min(max(int(task.get("acceptance_command_timeout_seconds", 300)), 1), 1800)
    retries = min(max(int(task.get("acceptance_command_retries", 0)), 0), 10)
    base_backoff = min(max(int(task.get("acceptance_command_retry_backoff_seconds", 0)), 0), 60)
    attempts_total = 0
    backoff_seconds_total = 0

    for command in task["acceptance_commands"]:
        for attempt in range(1, retries + 2):
            attempts_total += 1
            observation = sandbox.execute(
                sandbox_id,
                {
                    "tool": "shell.exec",
                    "arguments": {
                        "argv": ["/bin/sh", "-lc", command],
                        "timeout": timeout_seconds,
                    },
                },
            )
            if observation.get("status") == "ok":
                break
            if attempt == retries + 1:
                return VerificationReport(
                    accepted=False,
                    patch_valid=False,
                    details=f"acceptance failed after {attempt} attempt(s): {command}",
                    acceptance_attempts_total=attempts_total,
                    acceptance_backoff_seconds_total=backoff_seconds_total,
                )

            if base_backoff > 0:
                delay_seconds = min(base_backoff * (2 ** (attempt - 1)), 60)
                backoff_seconds_total += delay_seconds
                time.sleep(delay_seconds)

    snapshot = _capture_sandbox(sandbox, sandbox_id)
    problem = _snapshot_problem(snapshot, "unified_diff", "sandbox")
    if problem:
        return VerificationReport(
            accepted=False,
            patch_valid=False,
            security_passed=False,
            details=problem,
            acceptance_attempts_total=attempts_total,
            acceptance_backoff_seconds_total=backoff_seconds_total,
        )
    verified_diff = snapshot["unified_diff"]
    patch_valid = bool(verified_diff)
    security = scan_patch(
        verified_diff,
        allowed_paths=task.get("allowed_paths"),
        forbidden_paths=task.get("forbidden_paths"),
    )

    hidden_passed = True
    for command in task.get("hidden_test_commands", []):
        observation = sandbox.execute(
            sandbox_id,
            {"tool": "shell.exec", "arguments": {"argv": ["/bin/sh", "-lc", command], "timeout": timeout_seconds}},
        )
        if observation.get("status") != "ok":
            hidden_passed = False
            break

    regression_passed = True
    for command in task.get("regression_test_commands", []):
        observation = sandbox.execute(
            sandbox_id,
            {"tool": "shell.exec", "arguments": {"argv": ["/bin/sh", "-lc", command], "timeout": timeout_seconds}},
        )
        if observation.get("status") != "ok":
            regression_passed = False
            break

    has_extra_verification = bool(task.get("hidden_test_commands", [])) or bool(task.get("regression_test_commands", []))
    if has_extra_verification and hidden_passed and regression_passed:
        snapshot = _capture_sandbox(sandbox, sandbox_id)
        problem = _snapshot_problem(snapshot, "unified_diff", "sandbox")
        if problem:
            return VerificationReport(
                accepted=False,
                patch_valid=False,
                security_passed=False,
                details=problem,
                acceptance_attempts_total=attempts_total,
                acceptance_backoff_seconds_total=backoff_seconds_total,
            )
        if snapshot["unified_diff"] != verified_diff:
            final_security = scan_patch(
                snapshot["unified_diff"],
                allowed_paths=task.get("allowed_paths"),
                forbidden_paths=task.get("forbidden_paths"),
            )
            return VerificationReport(
                accepted=False,
                hidden_tests_passed=hidden_passed,
                regression_tests_passed=regression_passed,
                patch_valid=False,
                security_passed=False,
                security_blocking_rule_ids=tuple(final_security["blocking_rule_ids"]),
                security_findings=tuple(final_security["findings"]),
                details="sandbox patch changed after functional verification",
                acceptance_attempts_total=attempts_total,
                acceptance_backoff_seconds_total=backoff_seconds_total,
            )

    accepted = patch_valid and hidden_passed and regression_passed and security["passed"]
    if not security["passed"]:
        details = "independent security gate rejected the patch"
    elif not patch_valid:
        details = "configured hidden/regression or patch verification failed"
    else:
        details = "all configured verification and security checks passed"

    return VerificationReport(
        accepted=accepted,
        hidden_tests_passed=hidden_passed,
        regression_tests_passed=regression_passed,
        patch_valid=patch_valid,
        security_passed=security["passed"],
        security_blocking_rule_ids=tuple(security["blocking_rule_ids"]),
        security_findings=tuple(security["findings"]),
        details=details,
        acceptance_attempts_total=attempts_total,
        acceptance_backoff_seconds_total=backoff_seconds_total,
    )
