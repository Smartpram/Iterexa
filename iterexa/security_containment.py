"""Model-independent emergency containment controls."""

from dataclasses import dataclass
from threading import Lock


@dataclass(frozen=True)
class ContainmentState:
    active: bool
    reason: str | None = None


class EmergencyStop:
    """Thread-safe kill switch checked by the agent before model and tool actions."""

    def __init__(self) -> None:
        self._lock = Lock()
        self._state = ContainmentState(active=False)

    def activate(self, reason: str) -> None:
        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("containment reason is required")
        with self._lock:
            self._state = ContainmentState(active=True, reason=reason.strip())

    def deactivate(self) -> None:
        with self._lock:
            self._state = ContainmentState(active=False)

    def state(self) -> ContainmentState:
        with self._lock:
            return self._state

    def is_active(self) -> bool:
        return self.state().active
