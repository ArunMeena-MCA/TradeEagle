"""LiteLLM adapter: any other provider (Azure OpenAI, Bedrock, Vertex, self-hosted) behind the same protocol.

Install with ``pip install te-ai[litellm]``. Model strings follow LiteLLM conventions, e.g. ``azure/<deployment>``.
"""
from __future__ import annotations

import base64
import json
from typing import Any

from te_ai.llm.base import LLMRequest, LLMResponse, ProviderError


class LiteLLMProvider:
    name = "litellm"

    def __init__(self, timeout: float = 120.0) -> None:
        try:
            import litellm  # noqa: F401
        except ImportError as e:  # pragma: no cover
            raise RuntimeError("litellm not installed: pip install 'te-ai[litellm]'") from e
        self.timeout = timeout

    async def complete(self, req: LLMRequest) -> LLMResponse:
        import litellm

        content: list[dict[str, Any]] = [{"type": "text", "text": req.user}]
        for a in req.attachments:
            if a.mime.startswith("image/"):
                url = f"data:{a.mime};base64,{base64.b64encode(a.data).decode()}"
                content.insert(0, {"type": "image_url", "image_url": {"url": url}})
        kwargs: dict[str, Any] = {}
        if req.json_schema is not None:
            kwargs["response_format"] = {"type": "json_schema",
                                         "json_schema": {"name": "output", "schema": req.json_schema, "strict": True}}
        try:
            resp = await litellm.acompletion(
                model=req.model, max_tokens=req.max_tokens, timeout=self.timeout,
                messages=[{"role": "system", "content": req.system}, {"role": "user", "content": content}], **kwargs)
        except Exception as e:  # litellm normalises provider errors into many classes
            raise ProviderError(str(e)) from e
        choice = resp.choices[0]
        text = choice.message.content or ""
        if isinstance(text, list | dict):
            text = json.dumps(text)
        usage = getattr(resp, "usage", None)
        return LLMResponse(text=text, model=req.model, provider=self.name,
                           input_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                           output_tokens=getattr(usage, "completion_tokens", 0) or 0,
                           stop_reason=choice.finish_reason)
