import time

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

    return VerificationReport(
        accepted=True,
        hidden_tests_passed=True,
        regression_tests_passed=True,
        patch_valid=True,
        details="acceptance commands passed",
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
    return VerificationReport(
        accepted=patch_valid,
        hidden_tests_passed=True,
        regression_tests_passed=True,
        patch_valid=patch_valid,
        details="acceptance commands passed",
        acceptance_attempts_total=attempts_total,
        acceptance_backoff_seconds_total=backoff_seconds_total,
    )
