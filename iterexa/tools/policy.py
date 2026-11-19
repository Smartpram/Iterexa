from pathlib import PurePosixPath

from iterexa.tools.schema import TOOLS


ALLOWED_TOOLS = {tool["name"] for tool in TOOLS}
ALLOWED_SHELL_COMMANDS = {"pytest", "python", "python3", "py", "pip", "ruff", "mypy", "git", "cmd"}
FORBIDDEN_GIT_SUBCOMMANDS = {"push", "commit", "merge", "rebase", "tag", "remote", "fetch", "pull"}


class PolicyViolation(ValueError):
    pass


def validate_action(action: dict, task: dict) -> dict:
    """Validate basic action shape and repository path policy."""
    if not isinstance(action, dict):
        raise PolicyViolation("action must be an object")

    tool = action.get("tool")
    arguments = action.get("arguments")
    if not isinstance(tool, str) or not isinstance(arguments, dict):
        raise PolicyViolation("action requires string tool and object arguments")
    if tool not in ALLOWED_TOOLS:
        raise PolicyViolation(f"tool is not allowed in MVP policy: {tool}")

    if tool == "shell.exec":
        argv = arguments.get("argv")
        if not isinstance(argv, list) or not argv or not all(isinstance(v, str) for v in argv):
            raise PolicyViolation("shell.exec requires non-empty argv list of strings")
        command = argv[0].lower()
        if command not in ALLOWED_SHELL_COMMANDS:
            raise PolicyViolation(f"shell command is not allowed in MVP policy: {command}")
        if command == "git" and len(argv) > 1:
            subcommand = argv[1].lower()
            if subcommand in FORBIDDEN_GIT_SUBCOMMANDS:
                raise PolicyViolation(f"git subcommand is not allowed in MVP policy: {subcommand}")

    if tool == "test.run":
        profile = arguments.get("profile")
        if profile is not None and not isinstance(profile, str):
            raise PolicyViolation("test.run profile must be a string when provided")

    path = arguments.get("path")
    if path:
        normalized = PurePosixPath(str(path)).as_posix()
        forbidden = task.get("forbidden_paths", [])
        if normalized.startswith("/") or ".." in PurePosixPath(normalized).parts:
            raise PolicyViolation("absolute and parent-relative paths are forbidden")

        for pattern in forbidden:
            if normalized.startswith(pattern.removesuffix("/**")):
                raise PolicyViolation(f"path is forbidden: {normalized}")

    return action
