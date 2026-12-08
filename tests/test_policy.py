import pytest

from iterexa.tools.policy import PolicyViolation, validate_action


def test_accepts_repository_relative_action():
    action = {"tool": "repo.read", "arguments": {"path": "src/parser.py"}}
    assert validate_action(action, {"forbidden_paths": []}) == action


@pytest.mark.parametrize("path", ["../secrets.txt", "/etc/passwd"])
def test_rejects_out_of_repository_paths(path):
    with pytest.raises(PolicyViolation):
        validate_action({"tool": "repo.read", "arguments": {"path": path}}, {})


def test_rejects_forbidden_path():
    with pytest.raises(PolicyViolation):
        validate_action(
            {"tool": "repo.read", "arguments": {"path": "infra/prod/config.yaml"}},
            {"forbidden_paths": ["infra/prod/**"]},
        )


def test_rejects_non_mvp_tool():
    with pytest.raises(PolicyViolation, match="not allowed"):
        validate_action({"tool": "git.push", "arguments": {}}, {})


def test_rejects_shell_exec_without_argv():
    with pytest.raises(PolicyViolation, match="argv"):
        validate_action({"tool": "shell.exec", "arguments": {}}, {})


def test_accepts_shell_exec_with_valid_argv():
    action = {"tool": "shell.exec", "arguments": {"argv": ["echo", "hello"]}}
    with pytest.raises(PolicyViolation, match="not allowed"):
        validate_action(action, {})


def test_rejects_forbidden_git_subcommand():
    with pytest.raises(PolicyViolation, match="git subcommand"):
        validate_action({"tool": "shell.exec", "arguments": {"argv": ["git", "push"]}}, {})


def test_accepts_allowed_git_subcommand():
    action = {"tool": "shell.exec", "arguments": {"argv": ["git", "status"]}}
    assert validate_action(action, {}) == action


def test_rejects_shell_metacharacters():
    action = {"tool": "shell.exec", "arguments": {"argv": ["python", "-c", "print('x') ; rm -rf /"]}}
    with pytest.raises(PolicyViolation, match="metacharacters"):
        validate_action(action, {})


def test_rejects_empty_patch_old_text():
    action = {"tool": "repo.apply_patch", "arguments": {"path": "src/a.py", "old_text": "", "new_text": "x"}}
    with pytest.raises(PolicyViolation, match="non-empty old_text"):
        validate_action(action, {})


def test_rejects_path_outside_allowed_paths():
    action = {"tool": "repo.read", "arguments": {"path": "infra/a.py"}}
    with pytest.raises(PolicyViolation, match="outside allowed_paths"):
        validate_action(action, {"allowed_paths": ["src/**"]})
