import os
import shutil

import pytest

# A protected release gate sets this so an unavailable daemon cannot pass by skipping.
DOCKER_REQUIRED = os.getenv("ITEREXA_REQUIRE_DOCKER") == "1"


def _unavailable(reason: str) -> None:
    if DOCKER_REQUIRED:
        pytest.fail(reason)
    pytest.skip(reason)


def test_real_docker_sandbox_execution_and_network_isolation():
    import json
    import subprocess

    from iterexa.sandbox.docker import DockerSandbox

    if shutil.which("docker") is None:
        _unavailable("Docker executable is required")
    preflight = subprocess.run(["docker", "info"], capture_output=True, text=True)
    if preflight.returncode != 0:
        _unavailable("Docker daemon is unavailable")

    sandbox = DockerSandbox()
    sandbox_id = sandbox.create({"task_id": "docker-integration"})
    try:
        inspected = subprocess.run(
            ["docker", "inspect", sandbox_id], check=True, capture_output=True, text=True
        )
        container = json.loads(inspected.stdout)[0]
        host_config = container["HostConfig"]
        assert host_config["NetworkMode"] == "none"
        assert host_config["NanoCpus"] == 1_000_000_000
        assert host_config["Memory"] == 1024**3
        assert host_config["PidsLimit"] == 128
        assert "ALL" in host_config["CapDrop"]
        assert any(
            option in {"no-new-privileges", "no-new-privileges:true"}
            for option in host_config["SecurityOpt"]
        )
        assert not any(mount["Type"] == "bind" for mount in container["Mounts"])

        result = sandbox.execute(
            sandbox_id,
            {"tool": "shell.exec", "arguments": {"argv": ["python", "-c", "print('sandbox-ok')"]}},
        )
        assert result["status"] == "ok"
        assert result["stdout"].strip() == "sandbox-ok"

        workspace = sandbox.execute(
            sandbox_id,
            {"tool": "shell.exec", "arguments": {"argv": ["python", "-c", "from pathlib import Path; p = Path('/workspace/sandbox-check'); p.write_text('ok'); p.unlink()"]}},
        )
        assert workspace["status"] == "ok"

        network = sandbox.execute(
            sandbox_id,
            {"tool": "shell.exec", "arguments": {"argv": ["python", "-c", "import urllib.request; urllib.request.urlopen('https://example.com', timeout=2)"], "timeout": 5}},
        )
        assert network["status"] == "error"

        host = sandbox.execute(
            sandbox_id,
            {"tool": "shell.exec", "arguments": {"argv": ["python", "-c", "import os; print(os.path.exists('/host'))"]}},
        )
        assert host["status"] == "ok"
        assert host["stdout"].strip() == "False"
    finally:
        sandbox.destroy(sandbox_id)

    destroyed = subprocess.run(["docker", "inspect", sandbox_id], capture_output=True, text=True)
    assert destroyed.returncode != 0
