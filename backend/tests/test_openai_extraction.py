from types import SimpleNamespace

import pytest

from backend.services.claude_extractor import ProposedExtraction, ProposedField
from backend.services.openai_extractor import OpenAIExtractor, openai_configured


class FakeCompletions:
    def __init__(self, parsed):
        self.parsed = parsed
        self.calls = []

    def parse(self, **request):
        self.calls.append(request)
        return SimpleNamespace(choices=[SimpleNamespace(
            finish_reason="stop",
            message=SimpleNamespace(parsed=self.parsed),
        )])


def test_openai_extractor_uses_structured_output_and_shared_validation():
    parsed = ProposedExtraction(fields=[ProposedField(
        name="weight", value="2.8", evidence="2.8 kg", status="captured",
    )])
    completions = FakeCompletions(parsed)
    extractor = OpenAIExtractor(client=SimpleNamespace(chat=SimpleNamespace(completions=completions)))

    result = extractor.extract("newborn", "Baby weight 2.8 kg")

    assert result.fields == {"weight": "2.8"}
    assert completions.calls[0]["response_format"] is ProposedExtraction
    assert completions.calls[0]["messages"][1]["content"] == "<utterance>\nBaby weight 2.8 kg\n</utterance>"


@pytest.mark.parametrize("env, expected", [
    ({}, False),
    ({"OPENAI_API_KEY": "sk-test"}, True),
    ({"OPENAI_API_KEY": "sk-test", "ASHA_EXTRACTOR": "rules"}, False),
    ({"ASHA_EXTRACTOR": "openai"}, True),
])
def test_openai_selection(monkeypatch, env, expected):
    for name in ("OPENAI_API_KEY", "ASHA_EXTRACTOR"):
        monkeypatch.delenv(name, raising=False)
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    assert openai_configured() is expected
