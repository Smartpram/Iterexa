import pytest

from iterexa.tools.dispatcher import ToolDispatcher


def test_dispatcher_executes_repo_read(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("x = 1\ny = 2\n", encoding="utf-8")

    dispatcher = ToolDispatcher(str(tmp_path))
    result = dispatcher.execute(
        {"tool": "repo.read", "arguments": {"path": "src/a.py", "start_line": 2, "line_count": 1}}
    )

    assert result["status"] == "ok"
    assert result["lines"] == ["y = 2"]


def test_dispatcher_executes_shell_command(tmp_path):
    dispatcher = ToolDispatcher(str(tmp_path))
    result = dispatcher.execute(
        {"tool": "shell.exec", "arguments": {"argv": ["git", "status"]}}
    )

    assert result["status"] in {"ok", "error"}
    assert "not allowed" not in result.get("message", "")


def test_dispatcher_blocks_disallowed_shell_command(tmp_path):
    dispatcher = ToolDispatcher(str(tmp_path))
    result = dispatcher.execute(
        {"tool": "shell.exec", "arguments": {"argv": ["powershell", "-c", "Get-Date"]}}
    )

    assert result["status"] == "error"
    assert "not allowed" in result["message"]


def test_dispatcher_blocks_forbidden_git_subcommand(tmp_path):
    dispatcher = ToolDispatcher(str(tmp_path))
    result = dispatcher.execute(
        {"tool": "shell.exec", "arguments": {"argv": ["git", "push"]}}
    )

    assert result["status"] == "error"
    assert "not allowed" in result["message"]


def test_dispatcher_list_tree_routes_to_repo_tool(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "x.py").write_text("x = 1\n", encoding="utf-8")
    dispatcher = ToolDispatcher(str(tmp_path))

    result = dispatcher.execute({"tool": "repo.list_tree", "arguments": {"depth": 3, "max_results": 20}})

    assert result["status"] == "ok"
    assert "src/" in result["paths"]
    assert "src/x.py" in result["paths"]


def test_dispatcher_search_routes_to_repo_tool(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "x.py").write_text("needle = 1\n", encoding="utf-8")
    dispatcher = ToolDispatcher(str(tmp_path))

    result = dispatcher.execute({"tool": "repo.search", "arguments": {"query": "needle", "max_results": 10}})

    assert result["status"] == "ok"
    assert result["matches"]
    assert result["matches"][0]["path"] == "src/x.py"


def test_dispatcher_apply_patch_routes_with_hash_precondition(tmp_path):
    (tmp_path / "src").mkdir()
    path = tmp_path / "src" / "x.py"
    path.write_text("x = 1\n", encoding="utf-8")
    dispatcher = ToolDispatcher(str(tmp_path))

    import hashlib

    original = path.read_text(encoding="utf-8")
    expected = hashlib.sha256(original.encode("utf-8")).hexdigest()
    result = dispatcher.execute(
        {
            "tool": "repo.apply_patch",
            "arguments": {
                "path": "src/x.py",
                "old_text": "x = 1",
                "new_text": "x = 2",
                "expected_sha256": expected,
            },
        }
    )

    assert result["status"] == "ok"
    assert "x = 2" in path.read_text(encoding="utf-8")


def test_dispatcher_test_run_uses_acceptance_timeout(monkeypatch, tmp_path):
    dispatcher = ToolDispatcher(str(tmp_path))
    observed = {"timeout": None}

    class _Completed:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def _fake_run(*args, **kwargs):
        observed["timeout"] = kwargs.get("timeout")
        return _Completed()

    monkeypatch.setattr("iterexa.tools.dispatcher.subprocess.run", _fake_run)

    result = dispatcher.execute(
        {"tool": "test.run", "arguments": {}},
        {"acceptance_commands": ["pytest -q"], "acceptance_command_timeout_seconds": 9},
    )

    assert result["status"] == "ok"
    assert observed["timeout"] == 9


def test_dispatcher_test_run_returns_timeout_error(monkeypatch, tmp_path):
    dispatcher = ToolDispatcher(str(tmp_path))

    def _fake_run(*args, **kwargs):
        import subprocess

        raise subprocess.TimeoutExpired(cmd="pytest -q", timeout=2)

    monkeypatch.setattr("iterexa.tools.dispatcher.subprocess.run", _fake_run)

    result = dispatcher.execute(
        {"tool": "test.run", "arguments": {}},
        {"acceptance_commands": ["pytest -q"], "acceptance_command_timeout_seconds": 2},
    )

    assert result["status"] == "error"
    assert result["exit_code"] == 124
    assert "timed out" in result["stderr"]


def test_dispatcher_test_run_retries_until_success(monkeypatch, tmp_path):
    dispatcher = ToolDispatcher(str(tmp_path))
    calls = {"count": 0}

    class _Failed:
        returncode = 1
        stdout = ""
        stderr = "failed"

    class _Success:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def _fake_run(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] == 1:
            return _Failed()
        return _Success()

    monkeypatch.setattr("iterexa.tools.dispatcher.subprocess.run", _fake_run)

    result = dispatcher.execute(
        {"tool": "test.run", "arguments": {}},
        {
            "acceptance_commands": ["pytest -q"],
            "acceptance_command_timeout_seconds": 5,
            "acceptance_command_retries": 1,
        },
    )

    assert result["status"] == "ok"
    assert calls["count"] == 2
    assert result["attempts_total"] == 2
    assert result["backoff_seconds_total"] == 0


def test_dispatcher_test_run_fails_after_retries_exhausted(monkeypatch, tmp_path):
    dispatcher = ToolDispatcher(str(tmp_path))
    calls = {"count": 0}

    class _Failed:
        returncode = 1
        stdout = ""
        stderr = "failed"

    def _fake_run(*args, **kwargs):
        calls["count"] += 1
        return _Failed()

    monkeypatch.setattr("iterexa.tools.dispatcher.subprocess.run", _fake_run)

    result = dispatcher.execute(
        {"tool": "test.run", "arguments": {}},
        {
            "acceptance_commands": ["pytest -q"],
            "acceptance_command_timeout_seconds": 5,
            "acceptance_command_retries": 2,
        },
    )

    assert result["status"] == "error"
    assert result["exit_code"] == 1
    assert calls["count"] == 3
    assert result["attempts_total"] == 3


def test_dispatcher_test_run_applies_exponential_backoff(monkeypatch, tmp_path):
    dispatcher = ToolDispatcher(str(tmp_path))
    calls = {"count": 0}
    delays = []

    class _Failed:
        returncode = 1
        stdout = ""
        stderr = "failed"

    class _Success:
        returncode = 0
        stdout = "ok"
        stderr = ""

    def _fake_run(*args, **kwargs):
        calls["count"] += 1
        if calls["count"] <= 2:
            return _Failed()
        return _Success()

    monkeypatch.setattr("iterexa.tools.dispatcher.subprocess.run", _fake_run)
    monkeypatch.setattr("iterexa.tools.dispatcher.time.sleep", delays.append)

    result = dispatcher.execute(
        {"tool": "test.run", "arguments": {}},
        {
            "acceptance_commands": ["pytest -q"],
            "acceptance_command_timeout_seconds": 5,
            "acceptance_command_retries": 2,
            "acceptance_command_retry_backoff_seconds": 2,
        },
    )

    assert result["status"] == "ok"
    assert delays == [2, 4]
    assert result["attempts_total"] == 3
    assert result["backoff_seconds_total"] == 6
