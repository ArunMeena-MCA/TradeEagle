"""Native Anthropic adapter (Claude). Uses structured outputs, effort, prompt caching and refusal fallbacks.

Notes for current Claude models:
- JSON output is constrained with ``output_config.format`` (json_schema); we still validate in the gateway.
- Depth/cost is tuned with ``output_config.effort``; sampling params (temperature/top_p) are not sent.
- The (long, stable) system prompt is cached with ``cache_control``.
- On Opus/Sonnet 5.5 a server-side fallback (beta) re-runs a refused request on a fallback model in the same
  call; on other models a refusal raises ``ProviderRefusal`` and the gateway tries the configured fallback.
"""
from __future__ import annotations

import base64
from typing import Any

import anthropic

from te_ai.llm.base import LLMRequest, LLMResponse, ProviderError, ProviderRefusal, SchemaRejected

_SERVER_FALLBACK_MODELS = {"claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5-2"}
_SERVER_FALLBACK_BETA = "server-side-fallback-2026-07-01"


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str | None, base_url: str | None = None, timeout: float = 120.0,
                 max_retries: int = 2, server_fallbacks: bool = True) -> None:
        self.client = anthropic.AsyncAnthropic(api_key=api_key, base_url=base_url, timeout=timeout,
                                               max_retries=max_retries)
        self.server_fallbacks = server_fallbacks

    def _content(self, req: LLMRequest) -> list[dict[str, Any]]:
        blocks: list[dict[str, Any]] = []
        for a in req.attachments:
            b64 = base64.standard_b64encode(a.data).decode("ascii")
            if a.mime == "application/pdf":
                blocks.append({"type": "document", "source": {"type": "base64", "media_type": a.mime, "data": b64}})
            else:
                blocks.append({"type": "image", "source": {"type": "base64", "media_type": a.mime, "data": b64}})
        blocks.append({"type": "text", "text": req.user})
        return blocks

    async def complete(self, req: LLMRequest) -> LLMResponse:
        system: list[dict[str, Any]] = [{"type": "text", "text": req.system}]
        if req.cache_system:
            system[0]["cache_control"] = {"type": "ephemeral"}
        output_config: dict[str, Any] = {}
        if req.effort:
            output_config["effort"] = req.effort
        if req.json_schema is not None:
            output_config["format"] = {"type": "json_schema", "schema": req.json_schema}
        params: dict[str, Any] = {
            "model": req.model, "max_tokens": req.max_tokens, "system": system,
            "messages": [{"role": "user", "content": self._content(req)}],
        }
        if output_config:
            params["output_config"] = output_config
        use_server_fallback = self.server_fallbacks and req.model in _SERVER_FALLBACK_MODELS
        try:
            if use_server_fallback:
                msg = await self.client.beta.messages.create(betas=[_SERVER_FALLBACK_BETA], fallbacks="default",
                                                             **params)
            else:
                msg = await self.client.messages.create(**params)
        except anthropic.BadRequestError as e:
            if req.json_schema is not None and "schema" in str(e.message).lower():
                raise SchemaRejected(str(e.message)) from e
            raise ProviderError(f"bad request: {e.message}") from e
        except (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIConnectionError,
                anthropic.APITimeoutError) as e:
            raise ProviderError(f"transient: {e}") from e
        except anthropic.APIStatusError as e:
            raise ProviderError(f"api error {e.status_code}: {e.message}") from e

        if msg.stop_reason == "refusal":
            details = getattr(msg, "stop_details", None)
            raise ProviderRefusal("model declined the request", getattr(details, "category", None))
        if msg.stop_reason == "max_tokens":
            raise ProviderError("output truncated (max_tokens)")
        text = "".join(b.text for b in msg.content if getattr(b, "type", None) == "text")
        usage = msg.usage
        fallback = any(getattr(it, "type", "") == "fallback_message" for it in (getattr(usage, "iterations", None)
                                                                                 or []))
        return LLMResponse(
            text=text, model=msg.model, provider=self.name, input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens, cache_read_tokens=getattr(usage, "cache_read_input_tokens", 0) or 0,
            cache_write_tokens=getattr(usage, "cache_creation_input_tokens", 0) or 0, stop_reason=msg.stop_reason,
            served_by_fallback=fallback,
        )
