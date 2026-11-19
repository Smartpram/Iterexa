from iterexa.tools.repo import RepositoryTools


def test_repository_read_is_bounded(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "parser.py").write_text("line1\nline2\nline3\n", encoding="utf-8")

    result = RepositoryTools(str(tmp_path)).read("src/parser.py", start_line=2, line_count=1)

    assert result["status"] == "ok"
    assert result["lines"] == ["line2"]


def test_repository_read_rejects_escape(tmp_path):
    tools = RepositoryTools(str(tmp_path))

    try:
        tools.read("../secret.txt")
    except ValueError:
        return

    raise AssertionError("repository escape was accepted")


def test_repository_list_tree_returns_paths(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("print('x')\n", encoding="utf-8")

    result = RepositoryTools(str(tmp_path)).list_tree(depth=3, max_results=10)

    assert result["status"] == "ok"
    assert "src/" in result["paths"]
    assert "src/a.py" in result["paths"]


def test_repository_search_finds_text(tmp_path):
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "a.py").write_text("hello world\n", encoding="utf-8")

    result = RepositoryTools(str(tmp_path)).search("hello")

    assert result["status"] == "ok"
    assert result["matches"]
    assert result["matches"][0]["path"] == "src/a.py"


def test_repository_apply_patch_with_hash_precondition(tmp_path):
    (tmp_path / "src").mkdir()
    path = tmp_path / "src" / "a.py"
    path.write_text("x = 1\n", encoding="utf-8")
    tools = RepositoryTools(str(tmp_path))

    import hashlib

    original = path.read_text(encoding="utf-8")
    expected = hashlib.sha256(original.encode("utf-8")).hexdigest()

    result = tools.apply_patch("src/a.py", "x = 1", "x = 2", expected_sha256=expected)

    assert result["status"] == "ok"
    assert "x = 2" in path.read_text(encoding="utf-8")


def test_repository_apply_patch_rejects_hash_mismatch(tmp_path):
    (tmp_path / "src").mkdir()
    path = tmp_path / "src" / "a.py"
    path.write_text("x = 1\n", encoding="utf-8")

    result = RepositoryTools(str(tmp_path)).apply_patch(
        "src/a.py",
        "x = 1",
        "x = 2",
        expected_sha256="deadbeef",
    )

    assert result["status"] == "error"
    assert "precondition" in result["message"]
