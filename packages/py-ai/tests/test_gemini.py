"""Gemini provider + routing tests. The Gemini API is faked: no network, no quota used."""
import json
from types import SimpleNamespace
from typing import ClassVar

import pytest
from te_ai.factory import build_gateway
from te_ai.llm.base import LLMRequest, LLMResponse, ProviderRefusal, SchemaRejected
from te_ai.llm.gemini_provider import GeminiProvider
from te_core.config import Settings


def fake_response(text, finish="STOP"):
    return SimpleNamespace(
        text=text, prompt_feedback=None,
        candidates=[SimpleNamespace(finish_reason=SimpleNamespace(name=finish))],
        usage_metadata=SimpleNamespace(prompt_token_count=100, candidates_token_count=20, thoughts_token_count=5,
                                       cached_content_token_count=0))


def provider_returning(resp, seen=None):
    p = GeminiProvider(api_key="test-key")

    async def generate_content(model, contents, config):
        if seen is not None:
            seen.update(model=model, config=config)
        return resp

    p.client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate_content)))
    return p


async def test_gemini_provider_json_output_and_usage():
    seen = {}
    schema = {"type": "object", "properties": {"ok": {"type": "boolean"}}, "required": ["ok"]}
    p = provider_returning(fake_response('{"ok": true}'), seen)
    r = await p.complete(LLMRequest(model="gemini-3.6-flash", system="s", user="u", json_schema=schema, effort="low",
                                    max_tokens=512))
    assert json.loads(r.text) == {"ok": True}
    assert (r.input_tokens, r.output_tokens, r.provider) == (100, 25, "gemini")
    assert seen["model"] == "gemini-3.6-flash"
    assert seen["config"].response_mime_type == "application/json"
    assert seen["config"].response_json_schema == schema
    assert seen["config"].max_output_tokens >= 16384  # floor for thinking models
    assert seen["config"].thinking_config.thinking_level.name == "LOW"


async def test_gemini_safety_block_is_a_refusal():
    with pytest.raises(ProviderRefusal):
        await provider_returning(fake_response("", "SAFETY")).complete(LLMRequest(model="m", system="s", user="u"))


def test_gemini_routes_and_claude_config_kept():
    s = Settings(llm_provider_default="gemini", gemini_api_key="k", gemini_model="gemini-3.6-flash",
                 gemini_model_overrides={"classification": "gemini-x-pro"})
    gw = build_gateway(s)
    assert gw.routes["extraction"] == "gemini:gemini-3.6-flash"
    assert gw.routes["classification"] == "gemini:gemini-x-pro"
    assert s.llm_route_extraction.startswith("anthropic:")  # Claude routes untouched for later


def test_missing_key_fails_clearly():
    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        build_gateway(Settings(llm_provider_default="gemini", gemini_api_key=""))


async def test_gateway_moves_schema_into_prompt_when_provider_rejects_it():
    class SchemaShy:
        name = "gemini"
        calls: ClassVar[list[LLMRequest]] = []

        async def complete(self, req):
            self.calls.append(LLMRequest(**{**req.__dict__}))
            if req.json_schema is not None:
                raise SchemaRejected("unsupported schema")
            out = {"doc_type": "commercial_invoice", "confidence": 0.9, "is_continuation": False,
                   "title_line_key": "p1-l001", "reason": "title"}
            return LLMResponse(text=json.dumps(out),
                               model="m", provider="gemini")

    gw = build_gateway(Settings(llm_provider_default="mock"))
    shy = SchemaShy()
    gw.providers["gemini"], gw.routes["classification"] = shy, "gemini:m"
    res = await gw.run("classify.page", {"previous_type": "none", "page_no": 1,
                                         "page_text": "[p1-l001] COMMERCIAL INVOICE"})
    assert res.data["doc_type"] == "commercial_invoice"
    assert shy.calls[1].json_schema is None and '"doc_type"' in shy.calls[1].user
