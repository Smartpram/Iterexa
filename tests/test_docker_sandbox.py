import pytest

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
