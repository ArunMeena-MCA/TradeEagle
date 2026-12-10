"""Document verification API (docs/api-contract-verification.md) - powers the /dashboard page."""
from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, File, Form, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from te_core.config import get_settings
from te_core.errors import NotFound
from te_core.models import VerificationPack, VerifiedDocument
from te_core.tenancy import Principal
from te_engine import verification as vs
from te_engine.intake import Upload
from te_engine.services import get_services
from te_rules.verification import rulebook

from te_api.deps import get_session, perm
from te_api.jobs import principal_payload
from te_api.timefmt import iso_utc

router = APIRouter(prefix="/verification", tags=["document verification"])
_tasks: set[asyncio.Task[None]] = set()

_ORDER = {"fail": 0, "warn": 1, "manual": 2, "pass": 3, "na": 4}



def _iso(v: Any) -> str | None:
    return iso_utc(v)


def pack_json(pack: VerificationPack, counts: dict[str, int], reference: dict[str, Any] | None) -> dict[str, Any]:
    return {"id": str(pack.id), "name": pack.name, "created_at": _iso(pack.created_at), "counts": counts,
            "reference": reference}


def summary(d: VerifiedDocument, pack_name: str) -> dict[str, Any]:
    return {
        "id": str(d.id), "pack_id": str(d.pack_id), "pack_name": pack_name, "filename": d.filename,
        "page_from": d.page_from, "page_to": d.page_to, "file_page_count": d.file_page_count,
        "doc_type": d.doc_type, "doc_type_label": vs.doc_type_label(d.doc_type),
        "doc_type_confidence": d.doc_type_confidence, "status": d.status, "stage": d.stage or "queued",
        "stage_at": _iso(d.stage_at), "score": d.score,
        "counts": d.counts or {"passed": 0, "failed": 0, "warnings": 0, "manual": 0},
        "headline": d.headline, "key_fields": d.key_fields or {"document_number": None, "issue_date": None,
                                                               "amount": None, "currency": None, "party": None},
        "review": {"decision": d.review_decision, "note": d.review_note, "by": d.reviewed_by,
                   "at": _iso(d.reviewed_at)} if d.review_decision else None,
        "error": d.error, "uploaded_at": _iso(d.created_at), "verified_at": _iso(d.verified_at),
    }


def detail(d: VerifiedDocument, pack_name: str) -> dict[str, Any]:
    fi = d.file_info or {}
    return {
        **summary(d, pack_name),
        "file_info": {"mime": fi.get("mime", d.mime), "size_bytes": d.size_bytes, "sha256": d.sha256,
                      "producer": fi.get("producer"), "creator": fi.get("creator"), "created": fi.get("created"),
                      "modified": fi.get("modified"), "incremental_updates": fi.get("incremental_updates", 0),
                      "text_source": fi.get("text_source", "native"), "ocr_engine": fi.get("ocr_engine", "pymupdf"),
                      "ocr_confidence": fi.get("ocr_confidence", 1.0)},
        "pages": d.ocr or [], "fields": d.fields or [],
        "results": sorted(d.results or [], key=lambda r: _ORDER.get(r["outcome"], 9)),
        "manual_checks": d.manual_checks or [],
        "extraction": {"provider": d.extraction["provider"], "model": d.extraction["model"]} if d.extraction else None,
    }


async def _references(session: AsyncSession, pack_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, Any]]:
    rows = (await session.execute(select(VerifiedDocument).where(
        VerifiedDocument.pack_id.in_(pack_ids),
        VerifiedDocument.doc_type.in_(("documentary_credit", "lc_application"))))).scalars().all()
    out: dict[uuid.UUID, dict[str, Any]] = {}
    # The issued credit (MT700) is the source of truth; the application only when there is no MT700.
    for r in sorted(rows, key=lambda r: r.doc_type == "documentary_credit"):
        e = r.extracted or {}

        def raw(f: str, e: dict[str, Any] = e) -> Any:
            return (e.get(f) or {}).get("raw")

        out[r.pack_id] = {"lc_number": raw("lc_number_reference"), "applicant": raw("applicant_name"),
                          "beneficiary": raw("beneficiary_name"), "currency": (e.get("currency") or {}).get("value"),
                          "amount": (e.get("amount") or {}).get("value")}
    return out


async def _packs(session: AsyncSession, packs: list[VerificationPack]) -> list[dict[str, Any]]:
    ids = [p.id for p in packs]
    counts = await vs.pack_counts(session, ids)
    refs = await _references(session, ids)
    return [pack_json(p, counts[p.id], refs.get(p.id)) for p in packs]


def _dispatch(coro_factory: Any) -> None:
    async def run() -> None:
        try:
            await coro_factory()
        except Exception:
            vs.log.exception("verification background run failed")

    task = asyncio.create_task(run())
    _tasks.add(task)
    task.add_done_callback(_tasks.discard)


async def _start_processing(pack_id: uuid.UUID, p: Principal, wait: bool) -> str:
    if get_settings().pipeline_mode == "celery":
        from celery import Celery

        Celery(broker=get_settings().redis_url).send_task(
            "te_worker.tasks.process_verification_pack", args=[str(pack_id), principal_payload(p)], queue="pipeline")
        return "queued"
    if wait:
        await vs.process_pack(pack_id, p)
        return "done"
    _dispatch(lambda: vs.process_pack(pack_id, p))
    return "queued"


# ---------------------------------------------------------------- packs
class PackCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)


@router.get("/packs")
async def list_packs(p: Principal = Depends(perm("documents:read")), session: AsyncSession = Depends(get_session)
                     ) -> list[dict[str, Any]]:
    packs = (await session.execute(select(VerificationPack).order_by(VerificationPack.created_at.desc())
                                   .limit(200))).scalars().all()
    return await _packs(session, list(packs))


@router.post("/packs", status_code=201)
async def create_pack(body: PackCreate, p: Principal = Depends(perm("documents:verify")),
                      session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    pack = await vs.get_or_create_pack(session, p, None, body.name)
    return (await _packs(session, [pack]))[0]


@router.post("/packs/{pack_id}/reverify")
async def reverify(pack_id: uuid.UUID, wait: bool = False, p: Principal = Depends(perm("documents:verify")),
                   session: AsyncSession = Depends(get_session)) -> dict[str, str]:
    if await session.get(VerificationPack, pack_id) is None:
        raise NotFound("pack not found")
    await session.commit()
    if wait:
        await vs.reverify_pack(pack_id, p)
        return {"status": "done"}
    _dispatch(lambda: vs.reverify_pack(pack_id, p))
    return {"status": "queued"}


@router.delete("/packs/{pack_id}")
async def delete_pack(pack_id: uuid.UUID, p: Principal = Depends(perm("documents:verify")),
                      session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """Delete a pack, all its documents and their stored files."""
    n = await vs.delete_pack(session, get_services().storage, p, pack_id)
    await session.commit()
    return {"deleted": True, "documents": n}


# ---------------------------------------------------------------- documents
@router.post("/documents")
async def upload_documents(files: list[UploadFile] = File(...), pack_id: uuid.UUID | None = Form(None),
                           pack_name: str | None = Form(None), wait: bool = False,
                           p: Principal = Depends(perm("documents:verify")),
                           session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    pack = await vs.get_or_create_pack(session, p, pack_id, pack_name)
    uploads = [Upload(f.filename or "upload", f.content_type, await f.read()) for f in files]
    docs, rejected = await vs.upload(session, get_services().storage, p, pack, uploads)
    await session.commit()
    if docs:
        await _start_processing(pack.id, p, wait)
    rows = (await session.execute(select(VerifiedDocument).where(VerifiedDocument.pack_id == pack.id)
                                  .order_by(VerifiedDocument.created_at, VerifiedDocument.page_from)
                                  .execution_options(populate_existing=True))).scalars().all()
    new_ids = {d.id for d in docs}
    new_shas = {d.storage_key for d in docs}
    out = [summary(r, pack.name) for r in rows if r.id in new_ids or r.storage_key in new_shas]
    return {"pack": (await _packs(session, [pack]))[0], "documents": out, "rejected": rejected}


def _utc(v: datetime) -> datetime:
    return v.replace(tzinfo=UTC) if v.tzinfo is None else v.astimezone(UTC)


def _in_window(stmt: Any, uploaded_from: datetime | None, uploaded_to: datetime | None) -> Any:
    """Upload-time window: ``uploaded_from`` inclusive, ``uploaded_to`` exclusive."""
    if uploaded_from is not None:
        stmt = stmt.where(VerifiedDocument.created_at >= _utc(uploaded_from))
    if uploaded_to is not None:
        stmt = stmt.where(VerifiedDocument.created_at < _utc(uploaded_to))
    return stmt


@router.get("/documents/counts")
async def document_counts(pack_id: uuid.UUID | None = None, uploaded_from: datetime | None = None,
                          uploaded_to: datetime | None = None, p: Principal = Depends(perm("documents:read")),
                          session: AsyncSession = Depends(get_session)) -> dict[str, int]:
    """Status totals (same shape as a pack's ``counts``) over all packs or one, optionally in an upload window."""
    out = {"documents": 0, "verified": 0, "suspicious": 0, "processing": 0, "failed": 0}
    stmt = select(VerifiedDocument.status, func.count()).group_by(VerifiedDocument.status)
    if pack_id:
        stmt = stmt.where(VerifiedDocument.pack_id == pack_id)
    stmt = _in_window(stmt, uploaded_from, uploaded_to)
    for status, n in (await session.execute(stmt)).all():
        out["documents"] += n
        key = "processing" if status in vs.ACTIVE else status
        if key in out:
            out[key] += n
    return out


@router.get("/documents")
async def list_documents(status: str | None = None, pack_id: uuid.UUID | None = None, q: str | None = None,
                         uploaded_from: datetime | None = None, uploaded_to: datetime | None = None,
                         limit: int = 100, offset: int = 0, p: Principal = Depends(perm("documents:read")),
                         session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    stmt = select(VerifiedDocument, VerificationPack.name).join(
        VerificationPack, VerificationPack.id == VerifiedDocument.pack_id)
    stmt = _in_window(stmt, uploaded_from, uploaded_to)
    if status:
        stmt = stmt.where(VerifiedDocument.status.in_(status.split(",")))
    if pack_id:
        stmt = stmt.where(VerifiedDocument.pack_id == pack_id)
    if q:
        like = f"%{q}%"
        stmt = stmt.where(or_(VerifiedDocument.filename.ilike(like), VerifiedDocument.doc_type.ilike(like),
                              VerificationPack.name.ilike(like)))
    total = (await session.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    rows = (await session.execute(stmt.order_by(VerifiedDocument.created_at.desc(), VerifiedDocument.page_from)
                                  .limit(min(limit, 500)).offset(offset))).all()
    return {"items": [summary(d, name) for d, name in rows], "total": total}


async def _get(session: AsyncSession, doc_id: uuid.UUID) -> tuple[VerifiedDocument, str]:
    d = await session.get(VerifiedDocument, doc_id)
    if d is None:
        raise NotFound("document not found")
    pack = await session.get(VerificationPack, d.pack_id)
    return d, pack.name if pack else ""


@router.get("/documents/{doc_id}")
async def get_document(doc_id: uuid.UUID, p: Principal = Depends(perm("documents:read")),
                       session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    d, name = await _get(session, doc_id)
    return detail(d, name)


@router.get("/documents/{doc_id}/file")
async def get_file(doc_id: uuid.UUID, p: Principal = Depends(perm("documents:read")),
                   session: AsyncSession = Depends(get_session)) -> Response:
    d, _ = await _get(session, doc_id)
    data = await get_services().storage.get(d.storage_key)
    return Response(content=data, media_type="application/pdf",
                    headers={"Content-Disposition": f'inline; filename="{d.filename}"', "Cache-Control": "no-store"})


@router.post("/documents/{doc_id}/retry")
async def retry_document(doc_id: uuid.UUID, wait: bool = False, p: Principal = Depends(perm("documents:verify")),
                         session: AsyncSession = Depends(get_session)) -> dict[str, str]:
    """Read the document again (OCR + AI extraction) and re-check its pack. Uses AI quota."""
    pack_id = await vs.retry_document(session, p, doc_id)
    await session.commit()
    return {"status": await _start_processing(pack_id, p, wait)}


@router.delete("/documents/{doc_id}")
async def delete_document(doc_id: uuid.UUID, p: Principal = Depends(perm("documents:verify")),
                          session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    """Delete one document; the rest of its pack is re-checked without it (the pack itself is kept)."""
    pack_id = await vs.delete_document(session, get_services().storage, p, doc_id)
    await session.commit()
    pack = await session.get(VerificationPack, pack_id)
    return {"deleted": True, "pack": (await _packs(session, [pack]))[0] if pack else None}


class ReviewBody(BaseModel):
    decision: Literal["verified", "suspicious"]
    note: str = Field(min_length=1, max_length=4000)


@router.post("/documents/{doc_id}/review")
async def review(doc_id: uuid.UUID, body: ReviewBody, p: Principal = Depends(perm("documents:verify")),
                 session: AsyncSession = Depends(get_session)) -> dict[str, Any]:
    d = await vs.review(session, p, doc_id, body.decision, body.note)
    pack = await session.get(VerificationPack, d.pack_id)
    return summary(d, pack.name if pack else "")


@router.get("/rules")
async def rules(p: Principal = Depends(perm("documents:read"))) -> list[dict[str, Any]]:
    return rulebook()
