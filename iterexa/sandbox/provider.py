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
        """Capture the candidate patch and verification artifacts."""

    @abstractmethod
    def destroy(self, sandbox_id: str) -> None:
        """Destroy the sandbox and its writable state."""
