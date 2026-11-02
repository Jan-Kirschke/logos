from __future__ import annotations

import json
from types import SimpleNamespace

import openai

from lnn.lir_parser import parse_to_lir


def _fake_client(captured: dict):
    def create(**kwargs):
        captured["request"] = kwargs
        content = json.dumps({"kind": "atom", "name": "test", "args": [], "operands": []})
        return SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content=content))]
        )

    def constructor(*, api_key: str, **kwargs):
        captured["client"] = {"api_key": api_key, **kwargs}
        return SimpleNamespace(
            chat=SimpleNamespace(completions=SimpleNamespace(create=create))
        )

    return constructor


def test_lir_parser_prefers_gemini_ai_studio_when_configured(monkeypatch) -> None:
    captured: dict = {}
    monkeypatch.setenv("GEMINI_API_KEY", "google-test-key")
    monkeypatch.setenv("OPENAI_API_KEY", "openai-test-key")
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.setattr(openai, "OpenAI", _fake_client(captured))

    result = parse_to_lir("arbitrary test claim")

    assert result.name == "test"
    assert captured["client"] == {
        "api_key": "google-test-key",
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
    }
    assert captured["request"]["model"] == "gemini-3.8-flash"


def test_lir_parser_keeps_openai_route_without_gemini_key(monkeypatch) -> None:
    captured: dict = {}
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("OPENAI_API_KEY", "openai-test-key")
    monkeypatch.setattr(openai, "OpenAI", _fake_client(captured))

    result = parse_to_lir("arbitrary test claim")

    assert result.name == "test"
    assert captured["client"] == {"api_key": "openai-test-key"}
    assert captured["request"]["model"] == "gpt-4o-mini"
