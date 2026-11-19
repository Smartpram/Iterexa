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
