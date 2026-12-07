"""LLMGateway: the single entry point for every LLM call in the platform.

Responsibilities (in order): prompt lookup + rendering -> PII redaction (tenant policy) -> provider routing with
fallbacks -> JSON parsing + schema validation with one repair retry -> PII restoration -> cost accounting ->
call recording (``llm_calls`` row + audit link). Callers receive validated data plus the ``call_id`` they must
store next to anything derived from it (explainability / audit).
"""
from __future__ import annotations

import json
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

import jsonschema
from te_core.ids import uuid7
from te_core.logging import get_logger

from te_ai.llm.base import (
    Attachment,
    LLMProvider,
    LLMRequest,
    LLMResponse,
    ProviderError,
    ProviderRefusal,
    SchemaRejected,
)
from te_ai.llm.pricing import cost_usd
from te_ai.pii import Redactor, restore
from te_ai.prompts import PromptRegistry

log = get_logger(__name__)


@dataclass
class CallRecord:
    id: uuid.UUID
    route: str
    provider: str
    model: str
    prompt_id: str
    prompt_version: str
    prompt_hash: str
    input_tokens: int
    output_tokens: int
    cache_read_tokens: int
    cost_usd: float
    latency_ms: int
    status: str
    error: str | None
    redaction_summary: dict[str, int]
    transaction_id: uuid.UUID | None
    request_text: str  # redacted
    response_text: str  # redacted (as returned by the model)


@dataclass
class GatewayResult:
    data: dict[str, Any]
    call_id: uuid.UUID
    model: str
    cost_usd: float
    attempts: list[str] = field(default_factory=list)


class LLMGatewayError(Exception):
    def __init__(self, message: str, call_id: uuid.UUID | None = None) -> None:
        super().__init__(message)
        self.call_id = call_id


Recorder = Callable[[CallRecord], Awaitable[None]]


def _extract_json(text: str) -> Any:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.S)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.S)
        if not m:
            raise
        return json.loads(m.group(0))


class LLMGateway:
    def __init__(self, providers: dict[str, LLMProvider], prompts: PromptRegistry, routes: dict[str, str],
                 fallbacks: dict[str, list[str]] | None = None, recorder: Recorder | None = None) -> None:
        """``routes``: route name -> "provider:model"; ``fallbacks``: route -> ["provider:model", ...]."""
        self.providers = providers
        self.prompts = prompts
        self.routes = routes
        self.fallbacks = fallbacks or {}
        self.recorder = recorder

    def _targets(self, route: str) -> list[tuple[str, str]]:
        out = []
        for spec in [self.routes[route], *self.fallbacks.get(route, [])]:
            provider, _, model = spec.partition(":")
            if provider not in self.providers:
                continue
            out.append((provider, model))
        if not out:
            raise LLMGatewayError(f"no provider configured for route '{route}'")
        return out

    async def run(self, prompt_key: str, variables: dict[str, Any], *, redaction_level: str = "pii",
                  schema_override: dict[str, Any] | None = None, attachments: list[Attachment] | None = None,
                  transaction_id: uuid.UUID | None = None, route: str | None = None) -> GatewayResult:
        prompt = self.prompts.get(prompt_key)
        route = route or prompt.route
        schema = schema_override or prompt.output_schema
        redactor = Redactor(redaction_level)
        red = redactor.redact(prompt.render_user(variables))
        attempts: list[str] = []
        last_error: str | None = None

        for provider_name, model in self._targets(route):
            provider = self.providers[provider_name]
            req = LLMRequest(model=model, system=prompt.system, user=red.text, json_schema=schema,
                             max_tokens=prompt.max_tokens, effort=prompt.effort, attachments=attachments or [],
                             metadata={"prompt_id": prompt.id, "variables": variables})
            for attempt in range(2):  # second attempt = repair retry with the validation error
                t0 = time.perf_counter()
                call_id = uuid7()
                resp: LLMResponse | None = None
                status, error = "ok", None
                try:
                    try:
                        resp = await provider.complete(req)
                    except SchemaRejected:
                        # provider can't constrain decoding with this schema: describe it in the prompt instead
                        req.user += ("\n\nReturn ONLY a JSON object (no prose, no code fence) matching this JSON "
                                     "schema:\n" + json.dumps(req.json_schema))
                        req.json_schema = None
                        resp = await provider.complete(req)
                    data = _extract_json(resp.text)
                    if schema is not None:
                        jsonschema.validate(data, schema)
                except (json.JSONDecodeError, jsonschema.ValidationError) as e:
                    status, error = "schema_error", str(e)[:500]
                except ProviderRefusal as e:
                    status, error = "refused", f"{e} ({e.category})"
                except ProviderError as e:
                    status, error = "provider_error", str(e)[:500]
                latency = int((time.perf_counter() - t0) * 1000)
                cost = cost_usd(resp.model if resp else model, resp.input_tokens if resp else 0,
                                resp.output_tokens if resp else 0, resp.cache_read_tokens if resp else 0,
                                resp.cache_write_tokens if resp else 0)
                rec = CallRecord(
                    id=call_id, route=route, provider=provider_name, model=resp.model if resp else model,
                    prompt_id=prompt.id, prompt_version=prompt.version, prompt_hash=prompt.hash,
                    input_tokens=resp.input_tokens if resp else 0, output_tokens=resp.output_tokens if resp else 0,
                    cache_read_tokens=resp.cache_read_tokens if resp else 0, cost_usd=cost, latency_ms=latency,
                    status=status if not (resp and resp.served_by_fallback and status == "ok") else "fallback_ok",
                    error=error, redaction_summary=red.summary, transaction_id=transaction_id,
                    request_text=req.user, response_text=resp.text if resp else "",
                )
                if self.recorder:
                    await self.recorder(rec)
                attempts.append(f"{provider_name}:{model}:{status}")
                if status == "ok":
                    return GatewayResult(data=restore(data, red.mapping), call_id=call_id, model=rec.model,
                                         cost_usd=cost, attempts=attempts)
                last_error = error
                log.warning("llm call failed", extra={"extra_fields": {"prompt": prompt.key, "status": status,
                                                                       "provider": provider_name}})
                if status == "schema_error" and attempt == 0:
                    req.user = (red.text + "\n\nYour previous answer was invalid: " + (error or "") +
                                "\nReturn ONLY JSON that matches the schema exactly.")
                    continue
                break  # provider error / refusal / second schema failure -> next fallback target
        raise LLMGatewayError(f"all providers failed for {prompt.key}: {last_error}; attempts={attempts}")
