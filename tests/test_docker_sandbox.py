import pytest
import shutil
import subprocess

import iterexa.sandbox.docker as docker_module


def test_docker_sandbox_requires_executable(monkeypatch):
    monkeypatch.setattr(docker_module.shutil, "which", lambda name: None)

    with pytest.raises(RuntimeError, match="Docker executable"):
        docker_module.DockerSandbox()


def test_docker_sandbox_reports_unavailable_daemon(monkeypatch):
    monkeypatch.setattr(docker_module.shutil, "which", lambda name: "C:/docker/docker.exe")

    class FailedProcess:
        returncode = 1
        stdout = ""
        stderr = "Cannot connect to the Docker daemon"

    monkeypatch.setattr(docker_module.subprocess, "run", lambda *args, **kwargs: FailedProcess())

    with pytest.raises(RuntimeError, match="Docker daemon is unavailable"):
        docker_module.DockerSandbox()


def test_docker_launch_flags_and_cleanup_after_command_timeout(monkeypatch):
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        if argv[1] == "exec":
            raise subprocess.TimeoutExpired(argv, kwargs["timeout"])
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(docker_module.shutil, "which", lambda name: "docker")
    monkeypatch.setattr(docker_module.subprocess, "run", run)
    sandbox = docker_module.DockerSandbox(image="test-image")
    sandbox_id = sandbox.create({"task_id": "test"})
    try:
        assert calls[1] == (
            [
                "docker", "run", "-d", "--name", sandbox_id,
                "--network", "none", "--cpus=1", "--memory=1g",
                "--pids-limit=128", "--cap-drop=ALL",
                "--security-opt=no-new-privileges", "test-image", "sleep", "infinity",
            ],
            {"check": True, "capture_output": True, "text": True},
        )
        assert sandbox_id in sandbox._containers
        result = sandbox.execute(
            sandbox_id, {"tool": "shell.exec", "arguments": {"argv": ["sleep", "10"], "timeout": 1}}
        )
        assert result == {"status": "error", "message": "command timed out"}
    finally:
        sandbox.destroy(sandbox_id)

    assert calls[-1] == (
        ["docker", "rm", "-f", sandbox_id],
        {"check": True, "capture_output": True},
    )
    assert sandbox_id not in sandbox._containers


def test_failed_docker_cleanup_keeps_container_registered_for_retry(monkeypatch):
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        if len(calls) == 1:
            raise subprocess.CalledProcessError(1, argv)
        return subprocess.CompletedProcess(argv, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr(docker_module.subprocess, "run", run)
    sandbox = docker_module.DockerSandbox.__new__(docker_module.DockerSandbox)
    sandbox._containers = {"sandbox-1": "sandbox-1"}
    with pytest.raises(subprocess.CalledProcessError):
        sandbox.destroy("sandbox-1")
    assert "sandbox-1" in sandbox._containers
    sandbox.destroy("sandbox-1")
    assert "sandbox-1" not in sandbox._containers
    assert calls == [
        (["docker", "rm", "-f", "sandbox-1"], {"check": True, "capture_output": True}),
        (["docker", "rm", "-f", "sandbox-1"], {"check": True, "capture_output": True}),
    ]


def test_failed_docker_launch_does_not_register_container(monkeypatch):
    def run(argv, **kwargs):
        if argv[1] == "run":
            raise subprocess.CalledProcessError(1, argv)
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")

    monkeypatch.setattr(docker_module.shutil, "which", lambda name: "docker")
    monkeypatch.setattr(docker_module.subprocess, "run", run)
    sandbox = docker_module.DockerSandbox()
    with pytest.raises(subprocess.CalledProcessError):
        sandbox.create({})
    assert sandbox._containers == {}


@pytest.mark.parametrize(
    ("output", "expected"),
    [(b"", "clean"), (b"private name\nwith newline\0", "untracked"), (b"\xff\0", "untracked")],
)
def test_docker_snapshot_captures_untracked_status_without_names(monkeypatch, output, expected):
    calls = []

    def run(argv, **kwargs):
        calls.append((argv, kwargs))
        if len(calls) == 1:
            return subprocess.CompletedProcess(argv, 0, stdout="tracked diff", stderr="")
        return subprocess.CompletedProcess(argv, 0, stdout=output, stderr=b"")

    monkeypatch.setattr(docker_module.subprocess, "run", run)
    sandbox = docker_module.DockerSandbox.__new__(docker_module.DockerSandbox)
    result = sandbox.snapshot("sandbox-1")
    assert result == {"status": "ok", "unified_diff": "tracked diff", "exit_code": 0, "untracked_status": expected}
    assert calls[1][0] == ["docker", "exec", "sandbox-1", "git", "ls-files", "--others", "--exclude-standard", "-z", "--", ":/"]
    assert not calls[1][1].get("text", False)
    assert "private" not in str(result)


@pytest.mark.parametrize("failure", ["diff_exit", "status_exit", "exception", "malformed"])
def test_docker_snapshot_fails_closed_without_leaking_error_output(monkeypatch, failure):
    calls = []

    def run(argv, **kwargs):
        calls.append(argv)
        if failure == "diff_exit":
            return subprocess.CompletedProcess(argv, 128, stdout="private diff", stderr="private error")
        if len(calls) == 1:
            return subprocess.CompletedProcess(argv, 0, stdout="tracked diff", stderr="")
        if failure == "exception":
            raise OSError("private filename")
        if failure == "malformed":
            return subprocess.CompletedProcess(argv, 0, stdout=b"private filename", stderr=b"")
        return subprocess.CompletedProcess(argv, 1, stdout=b"private filename\0", stderr=b"private error")

    monkeypatch.setattr(docker_module.subprocess, "run", run)
    sandbox = docker_module.DockerSandbox.__new__(docker_module.DockerSandbox)
    result = sandbox.snapshot("sandbox-1")
    assert result["status"] == "error"
    assert result["untracked_status"] == "error"
    assert result["unified_diff"] == ""
    assert "private" not in str(result)
    assert len(calls) == (1 if failure == "diff_exit" else 2)


@pytest.mark.skipif(shutil.which("git") is None, reason="Git is required")
def test_docker_snapshot_git_commands_against_real_worktree(tmp_path, monkeypatch):
    real_run = subprocess.run

    def git(*args):
        return real_run(["git", *args], cwd=tmp_path, check=True, capture_output=True)

    git("init")
    (tmp_path / ".gitignore").write_text("*.ignored\n", encoding="utf-8")
    (tmp_path / "nested").mkdir()
    tracked = tmp_path / "nested" / "tracked.txt"
    tracked.write_text("old\n", encoding="utf-8")
    (tmp_path / "outside.txt").write_text("old outside\n", encoding="utf-8")
    git("add", ".gitignore", "nested/tracked.txt", "outside.txt")
    git("-c", "user.name=Test", "-c", "user.email=test@example.test", "commit", "-m", "baseline")
    tracked.write_text("staged\n", encoding="utf-8")
    git("add", "nested/tracked.txt")
    tracked.write_text("unstaged\n", encoding="utf-8")
    (tmp_path / "outside.txt").write_text("new outside\n", encoding="utf-8")
    (tmp_path / "ignored.ignored").write_text("ignored", encoding="utf-8")

    def docker_exec(argv, **kwargs):
        assert argv[:3] == ["docker", "exec", "sandbox-1"]
        return real_run(argv[3:], cwd=tmp_path / "nested", **kwargs)

    monkeypatch.setattr(docker_module.subprocess, "run", docker_exec)
    sandbox = docker_module.DockerSandbox.__new__(docker_module.DockerSandbox)
    result = sandbox.snapshot("sandbox-1")
    assert result["status"] == "ok"
    assert result["untracked_status"] == "clean"
    assert "+unstaged" in result["unified_diff"]
    assert "+new outside" in result["unified_diff"]

    (tmp_path / "private name.txt").write_text("private contents", encoding="utf-8")
    result = sandbox.snapshot("sandbox-1")
    assert result["status"] == "ok"
    assert result["untracked_status"] == "untracked"
    assert "private" not in str(result)
