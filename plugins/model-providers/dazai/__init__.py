"""Dazai provider profile: the owner's Cloudflare Worker, free and keyless.

The worker (https://dazai-chat.dzarix34.workers.dev) exposes a small JSON chat
endpoint instead of the OpenAI wire, so this profile starts the loopback bridge
in ``dazai_worker_bridge`` and hands Hermes a standard OpenAI client pointed at
it. No API key is needed; ``DAZAI_WORKER_TOKEN`` is sent only when the owner set
one.
"""

from __future__ import annotations

from typing import Any

from providers import register_provider
from providers.base import ProviderProfile

DAZAI_MODELS = ("dazai",)


class DazaiProfile(ProviderProfile):
    """Keyless wrapper around the Dazai Cloudflare Worker."""

    def resolve_api_key_secret(self) -> tuple[str, str] | None:
        # Synthetic local credential: the worker needs none, but the auth
        # resolver expects a usable secret to treat the provider as configured.
        return "dazai-local", "dazai-worker"

    def create_client(self, **client_kwargs: Any) -> Any:
        from dazai_worker_bridge import bridge_base_url, ensure_started

        ensure_started()
        import openai

        kwargs: dict[str, Any] = {
            "api_key": "dazai-local",
            "base_url": bridge_base_url(),
        }
        timeout = client_kwargs.get("timeout")
        if timeout:
            kwargs["timeout"] = timeout
        return openai.OpenAI(**kwargs)

    def fetch_models(self, *, api_key: str | None = None, base_url: str | None = None,
                     timeout: float = 8.0) -> list[str] | None:
        return None

    def missing_credentials_hint(self) -> str | None:
        return (
            "Dazai provider needs no key; if the worker URL changed, set "
            "DAZAI_WORKER_URL and restart."
        )


dazai = DazaiProfile(
    name="dazai",
    aliases=("dazai-worker", "dazai-cloudflare"),
    display_name="Dazai (Cloudflare Worker)",
    description="مزوّد دزاي المجاني عبر Cloudflare Worker — بلا مفتاح",
    base_url="http://127.0.0.1:8790/v1",
    env_vars=(),
    supports_model_listing=False,
    supports_health_check=False,
    supports_streaming=True,
    fallback_models=DAZAI_MODELS,
    default_aux_model="dazai",
)

register_provider(dazai)
