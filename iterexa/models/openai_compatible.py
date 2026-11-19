import json
from collections.abc import Callable, Iterable

from iterexa.models.base import ModelProvider


class OpenAICompatibleProvider(ModelProvider):
    """Adapter for OpenAI-compatible chat completion APIs with tool calls."""

    def __init__(self, *, client_create: Callable[..., object], model: str, temperature: float = 0.2):
        self.client_create = client_create
        self.model = model
        self.temperature = temperature

    def next_action(self, messages: Iterable[dict], tools: Iterable[dict]) -> dict:
        response = self.client_create(
            model=self.model,
            messages=list(messages),
            tools=[{"type": "function", "function": tool} for tool in tools],
            temperature=self.temperature,
        )

        message = response["choices"][0]["message"]
        tool_calls = message.get("tool_calls", [])
        if not tool_calls:
            raise ValueError("model response did not include tool call")

        function_call = tool_calls[0].get("function", {})
        name = function_call.get("name")
        arguments_text = function_call.get("arguments", "{}")
        arguments = json.loads(arguments_text) if isinstance(arguments_text, str) else arguments_text

        if not isinstance(name, str) or not isinstance(arguments, dict):
            raise ValueError("invalid tool call payload from model")
        return {"tool": name, "arguments": arguments}
