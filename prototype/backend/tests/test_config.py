from __future__ import annotations

from app.config import AGENT_NAMES, _backends, load_settings


def test_backends_default_and_overrides():
    assert _backends("", "foundry") == {k: "foundry" for k in AGENT_NAMES}
    b = _backends("deal_checker=fallback, nope=foundry, routing=bogus", "foundry")
    assert b["deal_checker"] == "fallback" and b["routing"] == "foundry" and "nope" not in b


def test_settings_from_the_container_environment(monkeypatch):
    monkeypatch.setenv("FOUNDRY_PROJECT_ENDPOINT", "https://example.services.ai.azure.com/api/projects/demo")
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://example.openai.azure.com/")
    monkeypatch.setenv("LLM_DEPLOYMENT", "chat")
    monkeypatch.delenv("LLM_PROVIDER", raising=False)
    s = load_settings()
    assert s.llm_provider == "azure_openai"
    assert set(s.agent_backends.values()) == {"foundry"}


def test_settings_without_azure_are_basic(monkeypatch):
    for name in ("FOUNDRY_PROJECT_ENDPOINT", "AZURE_OPENAI_ENDPOINT", "LLM_DEPLOYMENT", "LLM_PROVIDER", "AGENT_BACKENDS"):
        monkeypatch.delenv(name, raising=False)
    s = load_settings()
    assert s.llm_provider == "none" and set(s.agent_backends.values()) == {"fallback"}
