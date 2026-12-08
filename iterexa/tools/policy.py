from pathlib import PurePosixPath
import re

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
        if any(any(char in token for char in ";&|<>`\n\r") for token in argv[1:]):
            raise PolicyViolation("shell metacharacters are forbidden in MVP argv commands")
        if re.search(r"(^|[^a-z0-9_])(\.env|secrets?|credentials?|tokens?)([^a-z0-9_]|$)", " ".join(argv).lower()):
            raise PolicyViolation("secret or credential file access is forbidden")
        if command == "pip" and len(argv) > 1:
            joined = " ".join(argv[1:]).lower()
            if "--extra-index-url" in joined or "--index-url" in joined:
                raise PolicyViolation("unapproved dependency index sources are forbidden")
        if command == "git" and len(argv) > 1:
            subcommand = argv[1].lower()
            if subcommand in FORBIDDEN_GIT_SUBCOMMANDS:
                raise PolicyViolation(f"git subcommand is not allowed in MVP policy: {subcommand}")

    if tool == "repo.apply_patch" and "old_text" in arguments:
        if not isinstance(arguments.get("old_text"), str) or not arguments["old_text"]:
            raise PolicyViolation("repo.apply_patch requires non-empty old_text")

    if tool == "test.run":
        profile = arguments.get("profile")
        if profile is not None and not isinstance(profile, str):
            raise PolicyViolation("test.run profile must be a string when provided")
        if profile not in task.get("allowed_test_profiles", [None]):
            raise PolicyViolation(f"test.run profile is not allowed: {profile}")

    path = arguments.get("path")
    if path:
        normalized = PurePosixPath(str(path)).as_posix()
        forbidden = task.get("forbidden_paths", [])
        allowed = task.get("allowed_paths", ["**"])
        if normalized.startswith("/") or ".." in PurePosixPath(normalized).parts:
            raise PolicyViolation("absolute and parent-relative paths are forbidden")

        for pattern in forbidden:
            if normalized.startswith(pattern.removesuffix("/**")):
                raise PolicyViolation(f"path is forbidden: {normalized}")

        if "**" not in allowed:
            import fnmatch

            if not any(fnmatch.fnmatch(normalized, pattern) for pattern in allowed):
                raise PolicyViolation(f"path is outside allowed_paths: {normalized}")

    return action
