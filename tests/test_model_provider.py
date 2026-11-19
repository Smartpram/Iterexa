import pytest

from iterexa.models.openai_compatible import OpenAICompatibleProvider
from iterexa.tools.schema import TOOLS


def test_openai_provider_parses_tool_call_response():
    calls = []

    def fake_create(**kwargs):
        calls.append(kwargs)
        return {
            "choices": [
                {
                    "message": {
                        "tool_calls": [
                            {
                                "function": {
                                    "name": "repo.read",
                                    "arguments": '{"path": "src/parser.py"}',
                                }
                            }
                        ]
                    }
                }
            ]
        }

    provider = OpenAICompatibleProvider(client_create=fake_create, model="iterexa-model")
    action = provider.next_action([{"role": "user", "content": "read parser"}], TOOLS)

    assert action["tool"] == "repo.read"
    assert action["arguments"]["path"] == "src/parser.py"
    assert calls[0]["model"] == "iterexa-model"
    assert calls[0]["tools"]


def test_openai_provider_rejects_missing_tool_call():
    def fake_create(**kwargs):
        return {"choices": [{"message": {}}]}

    provider = OpenAICompatibleProvider(client_create=fake_create, model="iterexa-model")
    with pytest.raises(ValueError, match="did not include tool call"):
        provider.next_action([], TOOLS)
