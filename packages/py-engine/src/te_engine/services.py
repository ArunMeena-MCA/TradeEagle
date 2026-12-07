"""Process-wide service container (gateway, OCR, storage, sanctions list) and LLM call persistence."""
from __future__ import annotations

import json
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache

from sqlalchemy.ext.asyncio import AsyncSession
from te_ai.factory import build_gateway, build_ocr
from te_ai.llm.gateway import CallRecord, LLMGateway
from te_ai.ocr.base import OcrProvider
from te_core.config import get_settings
from te_core.models import LlmCall
from te_core.storage import ObjectStorage, get_storage, object_key
from te_core.tenancy import current_principal
from te_screening.lists import SanctionList, demo_list, load_list

_pending_calls: ContextVar[list[CallRecord] | None] = ContextVar("te_pending_llm_calls", default=None)


async def _collect(rec: CallRecord) -> None:
    bucket = _pending_calls.get()
    if bucket is not None:
        bucket.append(rec)


def start_call_collection() -> list[CallRecord]:
    bucket: list[CallRecord] = []
    _pending_calls.set(bucket)
    return bucket


async def flush_calls(session: AsyncSession, storage: ObjectStorage, bucket: list[CallRecord]) -> float:
    """Persist collected LLM calls (metadata in DB, redacted payloads in object storage). Returns total cost."""
    p = current_principal()
    assert p is not None
    total = 0.0
    for rec in bucket:
        key = object_key(p.tenant_id, "llm", f"{rec.id}.json")
        await storage.put(key, json.dumps({"request": rec.request_text, "response": rec.response_text}).encode(),
                          "application/json")
        session.add(LlmCall(
            id=rec.id, tenant_id=p.tenant_id, route=rec.route, provider=rec.provider, model=rec.model,
            prompt_id=rec.prompt_id, prompt_version=rec.prompt_version, prompt_hash=rec.prompt_hash,
            request_key=key, response_key=key, input_tokens=rec.input_tokens, output_tokens=rec.output_tokens,
            cache_read_tokens=rec.cache_read_tokens, cost_usd=rec.cost_usd, latency_ms=rec.latency_ms,
            status=rec.status, error=rec.error, redaction_summary=rec.redaction_summary,
            transaction_id=rec.transaction_id))
        total += rec.cost_usd
    bucket.clear()
    return total


@dataclass
class Services:
    gateway: LLMGateway
    ocr: OcrProvider
    storage: ObjectStorage
    sanctions: SanctionList


@lru_cache
def get_services() -> Services:
    s = get_settings()
    import os

    list_path = os.environ.get("SANCTIONS_LIST_PATH")
    return Services(gateway=build_gateway(s, recorder=_collect), ocr=build_ocr(s), storage=get_storage(),
                    sanctions=load_list(list_path) if list_path else demo_list())
