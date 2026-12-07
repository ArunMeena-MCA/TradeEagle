"""Native Google Gemini adapter (google-genai SDK), behind the same LLMProvider protocol as Claude.

- JSON output is requested with ``response_mime_type=application/json`` + ``response_json_schema``; the gateway
  still validates the result. If Gemini rejects a schema feature, ``SchemaRejected`` makes the gateway retry
  with the schema written into the prompt instead.
- No thinking/sampling parameters are sent (so any Gemini model id works); ``max_output_tokens`` has a floor
  because thinking models spend output tokens on reasoning before the answer.
- Data note: with the free / AI Studio tier Google may use prompts to improve its products. Use only synthetic
  or anonymised documents there; production needs a paid / Vertex AI project with a suitable data agreement.
"""
from __future__ import annotations

import asyncio

from google import genai
from google.genai import errors, types

from te_ai.llm.base import LLMRequest, LLMResponse, ProviderError, ProviderRefusal, SchemaRejected

MIN_OUTPUT_TOKENS = 16384  # room for the answer even if the model still thinks a lot
RETRIES = 3
# Prompt "effort" -> Gemini thinking level. Without this, thinking models can spend the whole output budget
# reasoning (measured: 7.8k of 8k tokens) and return truncated JSON. Extraction prompts use effort=low.
THINKING_LEVEL = {"low": "LOW", "medium": "MEDIUM", "high": "HIGH", "xhigh": "XHIGH", "max": "XHIGH"}
BACKOFF_SECONDS = (5, 15, 40)
_BLOCKED = {"SAFETY", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII", "RECITATION"}


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str, timeout: float = 120.0) -> None:
        self.client = genai.Client(api_key=api_key,
                                   http_options=types.HttpOptions(timeout=int(timeout * 1000)))

    async def _generate(self, model: str, parts: list[types.Part], config: types.GenerateContentConfig
                        ) -> types.GenerateContentResponse:
        """Retry rate limits (429) and server errors with backoff - free-tier keys have low per-minute quotas."""
        for attempt in range(RETRIES + 1):
            try:
                return await self.client.aio.models.generate_content(
                    model=model, contents=[types.Content(role="user", parts=parts)], config=config)
            except (errors.ClientError, errors.ServerError) as e:
                retryable = isinstance(e, errors.ServerError) or e.code == 429
                if not retryable or attempt == RETRIES:
                    raise
                await asyncio.sleep(BACKOFF_SECONDS[attempt])
        raise AssertionError("unreachable")

    async def complete(self, req: LLMRequest) -> LLMResponse:
        parts: list[types.Part] = [types.Part.from_bytes(data=a.data, mime_type=a.mime) for a in req.attachments]
        parts.append(types.Part.from_text(text=req.user))
        config = types.GenerateContentConfig(
            system_instruction=req.system,
            max_output_tokens=max(req.max_tokens, MIN_OUTPUT_TOKENS),
            response_mime_type="application/json" if req.json_schema is not None else None,
            response_json_schema=req.json_schema,
            thinking_config=types.ThinkingConfig(thinking_level=THINKING_LEVEL[req.effort])
            if req.effort in THINKING_LEVEL else None,
        )
        try:
            try:
                resp = await self._generate(req.model, parts, config)
            except errors.ClientError as e:
                if config.thinking_config is None or e.code != 400 or "think" not in str(e).lower():
                    raise
                config.thinking_config = None  # this model has no thinking levels: run with its default
                resp = await self._generate(req.model, parts, config)
        except errors.ClientError as e:
            msg = str(e)
            if req.json_schema is not None and e.code == 400 and "schema" in msg.lower():
                raise SchemaRejected(msg[:500]) from e
            raise ProviderError(f"gemini client error {e.code}: {msg[:500]}") from e
        except errors.ServerError as e:
            raise ProviderError(f"gemini server error {e.code}: {str(e)[:300]}") from e
        except errors.APIError as e:
            raise ProviderError(f"gemini api error: {str(e)[:300]}") from e

        feedback = getattr(resp, "prompt_feedback", None)
        if feedback is not None and getattr(feedback, "block_reason", None):
            raise ProviderRefusal("prompt blocked by Gemini", str(feedback.block_reason))
        finish = None
        if resp.candidates:
            fr = resp.candidates[0].finish_reason
            finish = getattr(fr, "name", None) or (str(fr) if fr else None)
        if finish in _BLOCKED:
            raise ProviderRefusal("response blocked by Gemini", finish)
        if finish == "MAX_TOKENS":
            raise ProviderError("output truncated (MAX_TOKENS)")
        text = resp.text or ""
        if not text:
            raise ProviderError(f"empty response from Gemini (finish={finish})")
        u = resp.usage_metadata
        output_tokens = ((u.candidates_token_count or 0) + (u.thoughts_token_count or 0)) if u else 0
        return LLMResponse(
            text=text, model=req.model, provider=self.name,
            input_tokens=(u.prompt_token_count or 0) if u else 0, output_tokens=output_tokens,
            cache_read_tokens=(u.cached_content_token_count or 0) if u else 0, stop_reason=finish,
        )
