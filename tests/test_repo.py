import shutil
import subprocess

import pytest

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


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is required")
def test_repository_diff_includes_staged_and_unstaged_tracked_changes(tmp_path):
    def git(*args):
        return subprocess.run(
            ["git", *args], cwd=tmp_path, check=True, capture_output=True, text=True
        )

    git("init")
    (tmp_path / "staged.txt").write_text("old staged\n", encoding="utf-8")
    (tmp_path / "unstaged.txt").write_text("old unstaged\n", encoding="utf-8")
    git("add", "staged.txt", "unstaged.txt")
    git("-c", "user.name=Test", "-c", "user.email=test@example.test", "commit", "-m", "baseline")
    (tmp_path / "staged.txt").write_text("new staged\n", encoding="utf-8")
    git("add", "staged.txt")
    (tmp_path / "staged new.txt").write_text("new staged file\n", encoding="utf-8")
    git("add", "staged new.txt")
    (tmp_path / "unstaged.txt").write_text("new unstaged\n", encoding="utf-8")

    result = RepositoryTools(str(tmp_path)).diff()

    assert result["status"] == "ok"
    assert result["untracked_status"] == "clean"
    assert "+new staged" in result["diff"]
    assert "+new staged file" in result["diff"]
    assert "+new unstaged" in result["diff"]


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is required")
def test_repository_diff_reports_untracked_across_worktree_but_ignores_gitignored(tmp_path):
    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init")
    (tmp_path / ".gitignore").write_text("*.ignored\n", encoding="utf-8")
    (tmp_path / "tracked.txt").write_text("old\n", encoding="utf-8")
    (tmp_path / "nested").mkdir()
    (tmp_path / "nested" / "tracked.txt").write_text("old\n", encoding="utf-8")
    git("add", ".gitignore", "tracked.txt", "nested/tracked.txt")
    git("-c", "user.name=Test", "-c", "user.email=test@example.test", "commit", "-m", "baseline")
    (tmp_path / "nested" / "tracked.txt").write_text("new\n", encoding="utf-8")
    (tmp_path / "tracked.txt").write_text("outside nested\n", encoding="utf-8")
    (tmp_path / "ignored.ignored").write_text("ignored content", encoding="utf-8")
    tools = RepositoryTools(str(tmp_path / "nested"))

    clean = tools.diff()
    assert clean["status"] == "ok"
    assert clean["untracked_status"] == "clean"
    assert "+new" in clean["diff"]
    assert "+outside nested" in clean["diff"]

    (tmp_path / "private name ü.txt").write_text("private contents", encoding="utf-8")
    result = tools.diff()
    assert result["status"] == "ok"
    assert result["untracked_status"] == "untracked"
    assert "private name" not in str(result)
    assert "private contents" not in str(result)


@pytest.mark.parametrize("failure", ["exit", "exception", "malformed"])
def test_repository_diff_fails_closed_when_untracked_inspection_fails(tmp_path, monkeypatch, failure):
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        if len(calls) == 1:
            return subprocess.CompletedProcess(argv, 0, stdout="tracked diff", stderr="")
        if failure == "exception":
            raise OSError("private filename or content")
        if failure == "malformed":
            return subprocess.CompletedProcess(argv, 0, stdout=b"private filename", stderr=b"")
        return subprocess.CompletedProcess(argv, 1, stdout=b"private filename\0", stderr=b"private contents")

    monkeypatch.setattr(subprocess, "run", run)
    result = RepositoryTools(str(tmp_path)).diff()
    assert result["status"] == "error"
    assert result["untracked_status"] == "error"
    assert result["diff"] == ""
    assert "private" not in str(result)
    assert calls[1][1:5] == ["ls-files", "--others", "--exclude-standard", "-z"]


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is required")
def test_verifier_rejects_real_untracked_file_even_with_tracked_candidate(tmp_path):
    from iterexa.verifier.runtime import verify_in_repository

    def git(*args):
        return subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init")
    (tmp_path / "tracked.txt").write_text("old\n", encoding="utf-8")
    git("add", "tracked.txt")
    git("-c", "user.name=Test", "-c", "user.email=test@example.test", "commit", "-m", "baseline")
    (tmp_path / "tracked.txt").write_text("staged\n", encoding="utf-8")
    git("add", "tracked.txt")
    (tmp_path / "tracked.txt").write_text("unstaged\n", encoding="utf-8")

    class Dispatcher:
        def execute(self, action, task):
            if action["tool"] == "test.run":
                return {"status": "ok"}
            return RepositoryTools(str(tmp_path)).diff()

    task = {"acceptance_commands": ["test"]}
    assert verify_in_repository(Dispatcher(), task).accepted is True
    (tmp_path / "private file.txt").write_text("private contents", encoding="utf-8")
    report = verify_in_repository(Dispatcher(), task)
    assert report.accepted is False
    assert report.security_passed is False
    assert "untracked" in report.details
    assert "private" not in str(report)
