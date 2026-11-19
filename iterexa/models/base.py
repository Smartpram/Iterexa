from abc import ABC, abstractmethod
from collections.abc import Iterable


class ModelProvider(ABC):
    @abstractmethod
    def next_action(self, messages: Iterable[dict], tools: Iterable[dict]) -> dict:
        """Return one constrained structured action."""
