import shutil
import subprocess
import uuid

from iterexa.sandbox.provider import SandboxProvider


class DockerSandbox(SandboxProvider):
    """Linux-container-backed MVP sandbox."""

    def __init__(self, image: str = "iterexa-dev-sandbox:latest"):
        if shutil.which("docker") is None:
            raise RuntimeError("Docker executable is required")

        try:
            completed = subprocess.run(
                ["docker", "info"],
                check=False,
                capture_output=True,
                text=True,
                timeout=10,
            )
        except subprocess.TimeoutExpired as exc:
            raise RuntimeError("Docker daemon preflight timed out") from exc

        if completed.returncode != 0:
            detail = (completed.stderr or completed.stdout).strip()
            raise RuntimeError(
                "Docker daemon is unavailable. Start Docker Desktop or the Linux Docker daemon."
                + (f" Details: {detail}" if detail else "")
            )

        self.image = image
        self._containers: dict[str, str] = {}

    def create(self, task: dict) -> str:
        sandbox_id = f"iterexa-{uuid.uuid4().hex[:12]}"
        subprocess.run(
            ["docker", "run", "-d", "--name", sandbox_id, "--network", "none", self.image, "sleep", "infinity"],
            check=True,
            capture_output=True,
            text=True,
        )
        self._containers[sandbox_id] = sandbox_id
        return sandbox_id

    def execute(self, sandbox_id: str, action: dict) -> dict:
        tool = action["tool"]
        arguments = action["arguments"]
        if tool != "shell.exec":
            return {"status": "unsupported", "tool": tool}

        argv = arguments.get("argv")
        timeout = min(int(arguments.get("timeout", 30)), 300)
        if not isinstance(argv, list) or not argv or not all(isinstance(v, str) for v in argv):
            return {"status": "error", "message": "shell.exec requires an argv array"}

        try:
            completed = subprocess.run(
                ["docker", "exec", sandbox_id, *argv],
                check=False,
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            return {
                "status": "ok" if completed.returncode == 0 else "error",
                "exit_code": completed.returncode,
                "stdout": completed.stdout[-100_000:],
                "stderr": completed.stderr[-100_000:],
            }
        except subprocess.TimeoutExpired:
            return {"status": "error", "message": "command timed out"}

    def snapshot(self, sandbox_id: str) -> dict:
        completed = subprocess.run(
            ["docker", "exec", sandbox_id, "git", "diff", "--binary"],
            check=False,
            capture_output=True,
            text=True,
        )
        return {"unified_diff": completed.stdout, "exit_code": completed.returncode}

    def destroy(self, sandbox_id: str) -> None:
        subprocess.run(["docker", "rm", "-f", sandbox_id], check=False, capture_output=True)
        self._containers.pop(sandbox_id, None)
