import time

from iterexa.security import scan_patch
from iterexa.verifier.report import VerificationReport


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

    diff_observation = dispatcher.execute({"tool": "repo.diff", "arguments": {}}, task)
    unified_diff = str(diff_observation.get("diff", "")).strip()
    patch_valid = bool(unified_diff)
    security = scan_patch(unified_diff)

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

    snapshot = sandbox.snapshot(sandbox_id)
    patch_valid = bool(snapshot.get("unified_diff"))
    security = scan_patch(str(snapshot.get("unified_diff", "")))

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
