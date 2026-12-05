from typing import Any, cast

import pytest

from apollo import llm


def test_base_url_accepts_both_endpoint_forms() -> None:
    expected = "https://jcf.openai.azure.com/openai/v1"
    assert llm.foundry_base_url("https://jcf.openai.azure.com/") == expected
    assert llm.foundry_base_url("https://jcf.openai.azure.com/openai/v1") == expected


def test_missing_settings_give_a_clear_error(monkeypatch) -> None:
    monkeypatch.setattr(llm, "load_dotenv", lambda: None)
    monkeypatch.delenv("APOLLO_LLM_PROVIDER", raising=False)
    for name in llm.REQUIRED:
        monkeypatch.delenv(name, raising=False)
    llm.get_chat_model.cache_clear()
    with pytest.raises(RuntimeError, match="AZURE_OPENAI_ENDPOINT"):
        llm.get_chat_model()


def test_model_is_built_from_environment(monkeypatch) -> None:
    monkeypatch.setattr(llm, "load_dotenv", lambda: None)
    monkeypatch.delenv("APOLLO_LLM_PROVIDER", raising=False)
    monkeypatch.setenv("AZURE_OPENAI_ENDPOINT", "https://jcf.openai.azure.com")
    monkeypatch.setenv("AZURE_OPENAI_API_KEY", "test-key")
    monkeypatch.setenv("APOLLO_CHAT_DEPLOYMENT", "apollo-gpt")
    llm.get_chat_model.cache_clear()
    model = cast(Any, llm.get_chat_model())
    assert model.model_name == "apollo-gpt"
    assert str(model.openai_api_base) == "https://jcf.openai.azure.com/openai/v1"
    assert model.temperature == 0.0


def test_groq_provider_reads_its_own_key(monkeypatch) -> None:
    monkeypatch.setattr(llm, "load_dotenv", lambda: None)
    monkeypatch.setenv("APOLLO_LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "test-key")
    monkeypatch.delenv("APOLLO_CHAT_MODEL", raising=False)
    llm.get_chat_model.cache_clear()
    model = cast(Any, llm.get_chat_model())
    assert model.model_name == "openai/gpt-oss-120b"
    assert str(model.openai_api_base) == "https://api.groq.com/openai/v1"
    assert model.temperature == 0.0


def test_groq_without_a_key_gives_a_clear_error(monkeypatch) -> None:
    monkeypatch.setattr(llm, "load_dotenv", lambda: None)
    monkeypatch.setenv("APOLLO_LLM_PROVIDER", "groq")
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    llm.get_chat_model.cache_clear()
    with pytest.raises(RuntimeError, match="GROQ_API_KEY"):
        llm.get_chat_model()


def test_ollama_needs_no_key_and_honours_the_model_setting(monkeypatch) -> None:
    monkeypatch.setattr(llm, "load_dotenv", lambda: None)
    for name in llm.REQUIRED:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("APOLLO_LLM_PROVIDER", "ollama")
    monkeypatch.setenv("APOLLO_CHAT_MODEL", "qwen3:4b")
    llm.get_chat_model.cache_clear()
    model = cast(Any, llm.get_chat_model())
    assert model.model_name == "qwen3:4b"
    assert str(model.openai_api_base) == "http://localhost:11434/v1"


def test_unknown_provider_is_rejected(monkeypatch) -> None:
    monkeypatch.setattr(llm, "load_dotenv", lambda: None)
    monkeypatch.setenv("APOLLO_LLM_PROVIDER", "openrouter")
    llm.get_chat_model.cache_clear()
    with pytest.raises(RuntimeError, match="Unknown APOLLO_LLM_PROVIDER"):
        llm.get_chat_model()
