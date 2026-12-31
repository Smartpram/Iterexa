from abc import ABC, abstractmethod


class SandboxProvider(ABC):
    @abstractmethod
    def create(self, task: dict) -> str:
        """Create an isolated sandbox and return its identifier."""

    @abstractmethod
    def execute(self, sandbox_id: str, action: dict) -> dict:
        """Execute one structured action in the sandbox."""

    @abstractmethod
    def snapshot(self, sandbox_id: str) -> dict:
        """Capture the patch, exit status, and nonignored untracked-file status.

        A successful snapshot contains ``status='ok'``, ``exit_code=0``, a
        string ``unified_diff``, and ``untracked_status`` of ``clean`` or
        ``untracked``. Missing or failed inspection must not appear clean.
        """

    @abstractmethod
    def destroy(self, sandbox_id: str) -> None:
        """Destroy the sandbox and its writable state."""
