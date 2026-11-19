import subprocess
import time

from iterexa.tools.repo import RepositoryTools


ALLOWED_SHELL_COMMANDS = {"pytest", "python", "python3", "py", "pip", "ruff", "mypy", "git", "cmd"}
FORBIDDEN_GIT_SUBCOMMANDS = {"push", "commit", "merge", "rebase", "tag", "remote", "fetch", "pull"}


class ToolDispatcher:
    """Dispatch structured agent tool calls for the local repository."""

    def __init__(self, repository_root: str):
        self.repo = RepositoryTools(repository_root)

    def execute(self, action: dict, task: dict | None = None) -> dict:
        tool = action.get("tool")
        arguments = action.get("arguments", {})

        if tool == "repo.read":
            return self.repo.read(
                relative_path=arguments["path"],
                start_line=int(arguments.get("start_line", 1)),
                line_count=int(arguments.get("line_count", 200)),
            )

        if tool == "repo.list_tree":
            return self.repo.list_tree(
                depth=int(arguments.get("depth", 4)),
                max_results=int(arguments.get("max_results", 500)),
            )

        if tool == "repo.search":
            return self.repo.search(
                query=str(arguments.get("query", "")),
                is_regexp=bool(arguments.get("is_regexp", False)),
                max_results=int(arguments.get("max_results", 100)),
            )

        if tool == "repo.apply_patch":
            return self.repo.apply_patch(
                relative_path=str(arguments["path"]),
                old_text=str(arguments.get("old_text", "")),
                new_text=str(arguments.get("new_text", "")),
                expected_sha256=arguments.get("expected_sha256"),
            )

        if tool == "repo.diff":
            return self.repo.diff()

        if tool == "shell.exec":
            argv = arguments.get("argv")
            timeout = min(int(arguments.get("timeout", 30)), 300)
            if not isinstance(argv, list) or not argv or not all(isinstance(v, str) for v in argv):
                return {"status": "error", "message": "shell.exec requires argv list"}

            command = argv[0].lower()
            if command not in ALLOWED_SHELL_COMMANDS:
                return {"status": "error", "message": f"shell command is not allowed: {command}"}
            if command == "git" and len(argv) > 1 and argv[1].lower() in FORBIDDEN_GIT_SUBCOMMANDS:
                return {"status": "error", "message": f"git subcommand is not allowed: {argv[1].lower()}"}

            completed = subprocess.run(
                argv,
                cwd=self.repo.root,
                check=False,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return {
                "status": "ok" if completed.returncode == 0 else "error",
                "exit_code": completed.returncode,
                "stdout": completed.stdout[-100_000:],
                "stderr": completed.stderr[-100_000:],
            }

        if tool == "test.run":
            commands = (task or {}).get("acceptance_commands", [])
            if not commands:
                return {"status": "error", "message": "no acceptance_commands configured"}
            timeout = min(max(int((task or {}).get("acceptance_command_timeout_seconds", 300)), 1), 1800)
            retries = min(max(int((task or {}).get("acceptance_command_retries", 0)), 0), 10)
            base_backoff = min(max(int((task or {}).get("acceptance_command_retry_backoff_seconds", 0)), 0), 60)
            last = {"status": "ok", "exit_code": 0, "stdout": "", "stderr": ""}
            attempts_total = 0
            backoff_seconds_total = 0
            for command in commands:
                for attempt in range(1, retries + 2):
                    attempts_total += 1
                    try:
                        completed = subprocess.run(
                            command,
                            cwd=self.repo.root,
                            check=False,
                            shell=True,
                            capture_output=True,
                            text=True,
                            timeout=timeout,
                        )
                        last = {
                            "status": "ok" if completed.returncode == 0 else "error",
                            "exit_code": completed.returncode,
                            "stdout": completed.stdout[-100_000:],
                            "stderr": completed.stderr[-100_000:],
                            "attempt": attempt,
                            "attempts_total": attempts_total,
                            "backoff_seconds_total": backoff_seconds_total,
                        }
                    except subprocess.TimeoutExpired:
                        last = {
                            "status": "error",
                            "exit_code": 124,
                            "stdout": "",
                            "stderr": f"acceptance command timed out after {timeout}s",
                            "attempt": attempt,
                            "attempts_total": attempts_total,
                            "backoff_seconds_total": backoff_seconds_total,
                        }

                    if last["status"] == "ok":
                        break

                    if attempt == retries + 1:
                        return last

                    if base_backoff > 0:
                        delay_seconds = min(base_backoff * (2 ** (attempt - 1)), 60)
                        backoff_seconds_total += delay_seconds
                        time.sleep(delay_seconds)
                        last["backoff_seconds_total"] = backoff_seconds_total
            return last

        return {"status": "unsupported", "tool": tool}
