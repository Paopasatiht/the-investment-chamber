"""Per-session model selection for live committee turns. Replay never opens a client."""

import os
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import urlsplit

from dotenv import load_dotenv

CHATGPT_MODEL = "gpt-6.3-astra"
CHATGPT_EFFORT = "low"
_provider = ContextVar("tic_provider", default=None)


class CodexError(RuntimeError):
    """A user-safe provider error. Never include a raw prompt or subprocess output."""


def _validated(value):
    if value not in ("chatgpt", "local"):
        raise ValueError("TIC_PROVIDER ต้องเป็น chatgpt หรือ local")
    return value


def current_provider():
    if provider := _provider.get():
        return provider
    load_dotenv(Path.cwd() / ".env")
    return _validated(os.environ.get("TIC_PROVIDER", "chatgpt").strip().lower())


@contextmanager
def provider_scope(value):
    token = _provider.set(_validated(value))
    try:
        yield
    finally:
        _provider.reset(token)


@asynccontextmanager
async def model_client():
    if current_provider() == "chatgpt":
        from investment_chamber.codex_client import CodexChatClient

        yield CodexChatClient(), CHATGPT_MODEL
    else:
        async with local_client() as client:
            yield client


@asynccontextmanager
async def local_client():
    import httpx
    from agent_framework.openai import OpenAIChatCompletionClient
    from openai import AsyncOpenAI

    load_dotenv(Path.cwd() / ".env")
    base = os.getenv("TIC_MODEL_BASE_URL", "http://127.0.0.1:8080/v1").rstrip("/")
    u = urlsplit(base)
    if (
        u.scheme != "http"
        or u.hostname != "127.0.0.1"
        or u.path != "/v1"
        or u.username
        or u.query
        or u.fragment
    ):
        raise ValueError("Expected a local MLX endpoint at http://127.0.0.1:PORT/v1")
    async with httpx.AsyncClient(trust_env=False, follow_redirects=False, timeout=120) as http:
        health = await http.get(base[:-3] + "/health")
        health.raise_for_status()
        h = health.json()
        model = h.get("loaded_model")
        if (
            not h.get("model_ready")
            or not model
            or Path(model).name != os.getenv("TIC_MODEL", "Qwen4-35B-A3B-MLX-3bit")
        ):
            raise RuntimeError("Expected local Qwen checkpoint is not ready.")
        sdk = AsyncOpenAI(api_key="local", base_url=base, http_client=http, max_retries=0)
        client = OpenAIChatCompletionClient(model=model, async_client=sdk)
        yield client, Path(model).name
