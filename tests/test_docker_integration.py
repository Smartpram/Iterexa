import pytest


pytestmark = pytest.mark.skipif(
    not __import__("shutil").which("docker"),
    reason="Docker executable is required",
)


def test_real_docker_sandbox_execution_and_network_isolation():
    import subprocess

    from iterexa.sandbox.docker import DockerSandbox

    preflight = subprocess.run(["docker", "info"], capture_output=True, text=True)
    if preflight.returncode != 0:
        pytest.skip("Docker daemon is unavailable")

    sandbox = DockerSandbox()
    sandbox_id = sandbox.create({"task_id": "docker-integration"})
    try:
        result = sandbox.execute(
            sandbox_id,
            {"tool": "shell.exec", "arguments": {"argv": ["python", "-c", "print('sandbox-ok')"]}},
        )
        assert result["status"] == "ok"
        assert result["stdout"].strip() == "sandbox-ok"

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
