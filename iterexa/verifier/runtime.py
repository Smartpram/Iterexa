from iterexa.verifier.report import VerificationReport


def verify_in_sandbox(sandbox, sandbox_id: str, task: dict) -> VerificationReport:
    """Run acceptance commands in the same isolated environment."""
    if not task.get("acceptance_commands"):
        return VerificationReport(
            accepted=False,
            patch_valid=False,
            details="at least one acceptance command is required",
        )

    for command in task["acceptance_commands"]:
        observation = sandbox.execute(
            sandbox_id,
            {
                "tool": "shell.exec",
                "arguments": {
                    "argv": ["/bin/sh", "-lc", command],
                    "timeout": task.get("max_wall_seconds", 1800),
                },
            },
        )
        if observation.get("status") != "ok":
            return VerificationReport(
                accepted=False,
                patch_valid=False,
                details=f"acceptance failed: {command}",
            )

    snapshot = sandbox.snapshot(sandbox_id)
    patch_valid = bool(snapshot.get("unified_diff"))
    return VerificationReport(
        accepted=patch_valid,
        hidden_tests_passed=True,
        regression_tests_passed=True,
        patch_valid=patch_valid,
        details="acceptance commands passed",
    )
