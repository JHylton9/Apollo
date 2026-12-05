"""Chat model factory for the agents: Groq or Ollama open-weight models, or Microsoft Foundry."""

from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from langchain_core.language_models import BaseChatModel
from langchain_openai import ChatOpenAI
from pydantic import SecretStr

REQUIRED = ("AZURE_OPENAI_ENDPOINT", "AZURE_OPENAI_API_KEY", "APOLLO_CHAT_DEPLOYMENT")

# OpenAI-compatible providers: (base URL, env var holding the key or None, default model).
PROVIDERS: dict[str, tuple[str, str | None, str]] = {
    "groq": ("https://api.groq.com/openai/v1", "GROQ_API_KEY", "openai/gpt-oss-120b"),
    "ollama": ("http://localhost:11434/v1", None, "qwen3:8b"),
}


def foundry_base_url(endpoint: str) -> str:
    """Accept either the resource endpoint or a full .../openai/v1 URL."""
    endpoint = endpoint.strip().rstrip("/")
    return endpoint if endpoint.endswith("/openai/v1") else f"{endpoint}/openai/v1"


@lru_cache(maxsize=4)
def get_chat_model(deployment: str | None = None, temperature: float = 0.0) -> BaseChatModel:
    """Return the chat model used by the coordinator and subagents.

    APOLLO_LLM_PROVIDER picks the backend: "groq", "ollama", or "foundry" (the default).
    """
    load_dotenv()
    provider = os.getenv("APOLLO_LLM_PROVIDER", "foundry").strip().lower()
    if provider in PROVIDERS:
        return compatible_chat_model(provider, deployment, temperature)
    if provider != "foundry":
        choices = ", ".join([*PROVIDERS, "foundry"])
        raise RuntimeError(f"Unknown APOLLO_LLM_PROVIDER '{provider}'. Use one of: {choices}.")
    required = [name for name in REQUIRED if not (deployment and name == "APOLLO_CHAT_DEPLOYMENT")]
    missing = [name for name in required if not os.getenv(name)]
    if missing:
        raise RuntimeError(
            f"Missing environment variables: {', '.join(missing)}. "
            "Copy .env.example to .env and fill in your Foundry deployment details."
        )
    return ChatOpenAI(
        model=deployment or os.environ["APOLLO_CHAT_DEPLOYMENT"],
        base_url=foundry_base_url(os.environ["AZURE_OPENAI_ENDPOINT"]),
        api_key=SecretStr(os.environ["AZURE_OPENAI_API_KEY"]),
        temperature=temperature,  # deterministic answers for legal and statistical lookups
        timeout=60,
        max_retries=0,  # retries are handled by ModelRetryMiddleware in Module 4
    )


def compatible_chat_model(provider: str, model: str | None, temperature: float) -> BaseChatModel:
    """An open-weight model behind an OpenAI-compatible endpoint (Groq cloud or local Ollama)."""
    base_url, key_name, default_model = PROVIDERS[provider]
    api_key = os.getenv(key_name) if key_name else "ollama"  # Ollama ignores the key
    if not api_key:
        raise RuntimeError(f"Missing environment variable: {key_name}. Add it to .env.")
    return ChatOpenAI(
        model=model or os.getenv("APOLLO_CHAT_MODEL") or default_model,
        base_url=base_url,
        api_key=SecretStr(api_key),
        temperature=temperature,
        timeout=180,  # a local model is slower than a cloud deployment
        max_retries=0,  # ModelRetryMiddleware still owns retries
    )
