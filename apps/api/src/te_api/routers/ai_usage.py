"""AI usage API - every LLM call the platform made: state, tokens, cost, latency and why failed calls failed.

Powers the /dashboard/ai-usage page. Rows come from ``llm_calls`` (one row per attempt, including repair retries
and fallbacks); the redacted request/response of each call is read from object storage on demand.
"""
from __future__ import annotations

import json
import re
import uuid
from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from te_core.config import get_settings
from te_core.errors import NotFound
from te_core.models import LlmCall, VerificationPack, VerifiedDocument
from te_core.models.base import utcnow
from te_core.tenancy import Principal
from te_engine import verification as vs
from te_engine.services import get_services

from te_api.deps import get_session, perm
from te_api.timefmt import iso_utc

router = APIRouter(prefix="/ai-usage", tags=["ai usage"])

OK_STATUSES = ("ok", "fallback_ok")
FAILED_STATUSES = ("schema_error", "provider_error", "refused")
MAX_PAYLOAD_CHARS = 20_000
_SUMMARY_ROW_CAP = 50_000  # aggregates are computed in Python over at most this many recent calls

_UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I)
_NUM = re.compile(r"\b\d{5,}\b")  # long ids only: keep HTTP codes such as 429 or 503 readable


def failure_reason(error: str | None) -> str:
    """Group-able form of an error message: first line, ids and long numbers masked, length capped."""
    if not error:
        return "No error message recorded"
    first = error.strip().splitlines()[0] if error.strip() else error
    first = _NUM.sub("#", _UUID.sub("<id>", first))
    first = re.sub(r"\s+", " ", first).strip()
    return first[:160] + ("…" if len(first) > 160 else "")


def _iso(v: Any) -> str | None:
    return iso_utc(v)


def _since(days: int | None) -> datetime | None:
    return utcnow() - timedelta(days=days) if days and days > 0 else None


def _is_ok(status: str) -> bool:
    return status in OK_STATUSES


def _p95(values: list[int]) -> int:
    if not values:
        return 0
    s = sorted(values)
    return s[min(len(s) - 1, round(0.95 * (len(s) - 1)))]


_MAX_BUCKETS = 400


def _bucket_key(at: datetime, hourly: bool) -> str:
    return at.strftime("%Y-%m-%dT%H:00:00") if hourly else at.strftime("%Y-%m-%d")


def _bucket_range(start: datetime, end: datetime, hourly: bool) -> list[str]:
    """UTC bucket keys from ``start`` to ``end`` inclusive (capped), at hour or day granularity."""
    start, end = start.replace(tzinfo=None), end.replace(tzinfo=None)
    step = timedelta(hours=1) if hourly else timedelta(days=1)
    cur = start.replace(minute=0, second=0, microsecond=0)
    if not hourly:
        cur = cur.replace(hour=0)
    keys: list[str] = []
    while cur <= end and len(keys) < _MAX_BUCKETS:
        keys.append(_bucket_key(cur, hourly))
        cur += step
    return keys


@router.get("/summary")
async def usage_summary(days: int = 7, p: Principal = Depends(perm("documents:read")),
                        session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """Totals, breakdowns by status / route / model, top failure reasons and a timeline for the window."""
    since = _since(days)
    stmt = select(LlmCall.route, LlmCall.provider, LlmCall.model, LlmCall.status, LlmCall.error,
                  LlmCall.input_tokens, LlmCall.output_tokens, LlmCall.cache_read_tokens, LlmCall.cost_usd,
                  LlmCall.latency_ms, LlmCall.created_at, LlmCall.id, LlmCall.transaction_id)
    if since is not None:
        stmt = stmt.where(LlmCall.created_at >= since)
    rows = (await session.execute(stmt.order_by(LlmCall.created_at.desc()).limit(_SUMMARY_ROW_CAP))).all()

    hourly = bool(days and 0 < days <= 2)
    totals = {"calls": 0, "succeeded": 0, "failed": 0, "input_tokens": 0, "output_tokens": 0,
              "cache_read_tokens": 0, "total_tokens": 0, "cost_usd": 0.0, "avg_latency_ms": 0, "p95_latency_ms": 0,
              "documents": 0}
    latencies: list[int] = []
    docs: set[uuid.UUID] = set()
    by_status: dict[str, int] = defaultdict(int)
    by_route: dict[str, dict[str, Any]] = {}
    by_model: dict[tuple[str, str], dict[str, Any]] = {}
    reasons: dict[tuple[str, str], dict[str, Any]] = {}
    timeline: dict[str, dict[str, Any]] = {}

    def bucket(acc: dict[str, Any], ok: bool, tin: int, tout: int, cost: float, lat: int) -> None:
        acc["calls"] += 1
        acc["failed"] += 0 if ok else 1
        acc["input_tokens"] += tin
        acc["output_tokens"] += tout
        acc["cost_usd"] += cost
        acc["_lat"] += lat

    def new() -> dict[str, Any]:
        return {"calls": 0, "failed": 0, "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0, "_lat": 0}

    for (route, provider, model, status, error, tin, tout, tcache, cost, lat, at, call_id, doc_id) in rows:
        tin, tout, tcache, lat, cost = tin or 0, tout or 0, tcache or 0, lat or 0, float(cost or 0)
        ok = _is_ok(status)
        totals["calls"] += 1
        totals["succeeded" if ok else "failed"] += 1
        totals["input_tokens"] += tin
        totals["output_tokens"] += tout
        totals["cache_read_tokens"] += tcache
        totals["cost_usd"] += cost
        latencies.append(lat)
        if doc_id is not None:
            docs.add(doc_id)
        by_status[status] += 1
        bucket(by_route.setdefault(route, new()), ok, tin, tout, cost, lat)
        bucket(by_model.setdefault((provider, model), new()), ok, tin, tout, cost, lat)
        key = _bucket_key(at, hourly)
        bucket(timeline.setdefault(key, new()), ok, tin, tout, cost, lat)
        if not ok:
            r = failure_reason(error)
            agg = reasons.setdefault((status, r), {"status": status, "reason": r, "calls": 0, "last_at": None,
                                                   "example_call_id": None, "routes": set(), "models": set()})
            agg["calls"] += 1
            agg["routes"].add(route)
            agg["models"].add(f"{provider}:{model}")
            if agg["last_at"] is None or at > agg["last_at"]:
                agg["last_at"], agg["example_call_id"] = at, call_id

    # every bucket of the window, empty ones included, so the chart's x axis is real time
    if rows:
        first = since if since is not None else min(r[10] for r in rows)
        for key in _bucket_range(first, utcnow(), hourly):
            timeline.setdefault(key, new())

    totals["total_tokens"] = totals["input_tokens"] + totals["output_tokens"]
    totals["cost_usd"] = round(totals["cost_usd"], 6)
    totals["avg_latency_ms"] = int(sum(latencies) / len(latencies)) if latencies else 0
    totals["p95_latency_ms"] = _p95(latencies)
    totals["documents"] = len(docs)

    def done(acc: dict[str, Any]) -> dict[str, Any]:
        lat = acc.pop("_lat")
        acc["avg_latency_ms"] = int(lat / acc["calls"]) if acc["calls"] else 0
        acc["cost_usd"] = round(acc["cost_usd"], 6)
        return acc

    s = get_settings()
    return {
        "window": {"days": days if days and days > 0 else None, "from": _iso(since), "to": _iso(utcnow()),
                   "granularity": "hour" if hourly else "day", "truncated": len(rows) >= _SUMMARY_ROW_CAP},
        "provider_default": s.llm_provider_default,
        "totals": totals,
        "by_status": [{"status": k, "calls": v} for k, v in sorted(by_status.items(), key=lambda kv: -kv[1])],
        "by_route": sorted(({"route": k, **done(v)} for k, v in by_route.items()), key=lambda x: -x["calls"]),
        "by_model": sorted(({"provider": k[0], "model": k[1], **done(v)} for k, v in by_model.items()),
                           key=lambda x: -x["calls"]),
        "failure_reasons": sorted(({**{k: v for k, v in r.items() if k not in ("routes", "models")},
                                    "last_at": _iso(r["last_at"]), "example_call_id": str(r["example_call_id"]),
                                    "routes": sorted(r["routes"]), "models": sorted(r["models"])}
                                   for r in reasons.values()), key=lambda x: -x["calls"])[:25],
        "timeline": [{"bucket": k, **done(v)} for k, v in sorted(timeline.items())],
    }


def _call_json(c: LlmCall, d: VerifiedDocument | None, pack_name: str | None) -> dict[str, Any]:
    return {
        "id": str(c.id), "created_at": _iso(c.created_at), "route": c.route, "provider": c.provider,
        "model": c.model, "prompt_id": c.prompt_id, "prompt_version": c.prompt_version, "status": c.status,
        "ok": _is_ok(c.status), "error": c.error, "failure_reason": None if _is_ok(c.status) else failure_reason(c.error),
        "input_tokens": c.input_tokens or 0, "output_tokens": c.output_tokens or 0,
        "cache_read_tokens": c.cache_read_tokens or 0,
        "total_tokens": (c.input_tokens or 0) + (c.output_tokens or 0),
        "cost_usd": float(c.cost_usd or 0), "latency_ms": c.latency_ms or 0,
        "document": {"id": str(d.id), "filename": d.filename, "doc_type": d.doc_type,
                     "doc_type_label": vs.doc_type_label(d.doc_type), "status": d.status,
                     "pack_id": str(d.pack_id), "pack_name": pack_name or ""} if d is not None else None,
    }


def _calls_query() -> Select[Any]:
    return (select(LlmCall, VerifiedDocument, VerificationPack.name)
            .outerjoin(VerifiedDocument, VerifiedDocument.id == LlmCall.transaction_id)
            .outerjoin(VerificationPack, VerificationPack.id == VerifiedDocument.pack_id))


@router.get("/calls")
async def list_calls(days: int = 7, status: str | None = None, route: str | None = None, model: str | None = None,
                     document_id: uuid.UUID | None = None, q: str | None = None, limit: int = 50, offset: int = 0,
                     p: Principal = Depends(perm("documents:read")),
                     session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """Call log, newest first. ``status`` is a comma list of statuses, or ``failed`` / ``ok`` for the groups."""
    stmt = _calls_query()
    since = _since(days)
    if since is not None:
        stmt = stmt.where(LlmCall.created_at >= since)
    if status:
        wanted: list[str] = []
        for s in status.split(","):
            wanted += list(FAILED_STATUSES) if s == "failed" else list(OK_STATUSES) if s == "ok" else [s]
        stmt = stmt.where(LlmCall.status.in_(wanted))
    if route:
        stmt = stmt.where(LlmCall.route == route)
    if model:
        stmt = stmt.where(LlmCall.model == model)
    if document_id:
        stmt = stmt.where(LlmCall.transaction_id == document_id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(LlmCall.error.ilike(like), LlmCall.model.ilike(like), LlmCall.prompt_id.ilike(like),
                              VerifiedDocument.filename.ilike(like)))
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await session.execute(stmt.order_by(LlmCall.created_at.desc()).limit(min(limit, 200))
                                  .offset(offset))).all()
    return {"items": [_call_json(c, d, name) for c, d, name in rows], "total": total}


@router.get("/calls/{call_id}")
async def get_call(call_id: uuid.UUID, p: Principal = Depends(perm("documents:read")),
                   session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """One call with its redacted request and response (PII replaced by placeholders before it was sent)."""
    row = (await session.execute(_calls_query().where(LlmCall.id == call_id))).first()
    if row is None:
        raise NotFound("LLM call not found")
    c, d, name = row
    request_text = response_text = None
    payload_error = None
    if c.request_key:
        try:
            body = json.loads(await get_services().storage.get(c.request_key))
            request_text, response_text = body.get("request"), body.get("response")
        except Exception as e:  # payload missing or unreadable: still show the metadata
            payload_error = f"payload not available: {type(e).__name__}"

    def cap(t: str | None) -> str | None:
        return t if t is None or len(t) <= MAX_PAYLOAD_CHARS else t[:MAX_PAYLOAD_CHARS] + "\n… (truncated)"

    return {**_call_json(c, d, name), "prompt_hash": c.prompt_hash, "redaction_summary": c.redaction_summary or {},
            "request": cap(request_text), "response": cap(response_text), "payload_error": payload_error}
