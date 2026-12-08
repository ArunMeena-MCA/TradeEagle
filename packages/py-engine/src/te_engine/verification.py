"""Document verification pipeline behind the /dashboard.

upload -> (per file) read text layer / OCR -> split into logical documents -> classify -> extract + ground (LLM)
-> run the verification rulebook over the whole pack -> verified / suspicious per document.

Rules are cheap and deterministic, so the whole pack is re-checked whenever a document is added; extraction (the
only LLM step) runs once per document.
"""
from __future__ import annotations

import hashlib
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any

import pymupdf
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from te_ai.classify import Segment, classify_pages, segment
from te_ai.extract import ExtractionResult, extract_document, flatten_fields, jsonable
from te_ai.ocr.native import page_count, to_pdf
from te_core.audit import record_audit
from te_core.config import get_settings
from te_core.db import session_scope
from te_core.errors import NotFound, ValidationFailed
from te_core.logging import get_logger
from te_core.models import VerificationPack, VerifiedDocument
from te_core.models.base import utcnow
from te_core.storage import ObjectStorage, object_key
from te_core.tenancy import Principal, reset_principal, set_principal
from te_domain.common import Evidenced
from te_domain.documents import DOC_TYPE_LABELS, DocType, model_for
from te_domain.layout import LayoutDocument, LayoutPage
from te_domain.swift_mt700 import FIELD_TAGS, SrcLine, looks_like_mt700, parse_mt700
from te_rules.verification import RULEBOOK_VERSION, PackContext, VDoc, manual_checks_for, run_pack
from te_screening import Subject, screen

from te_engine.intake import Upload, _expand, get_scanner, sniff_mime
from te_engine.services import flush_calls, get_services, start_call_collection

log = get_logger(__name__)
ACTIVE = ("queued", "processing")


# ---------------------------------------------------------------- upload
def pdf_info(original: bytes, mime: str) -> dict[str, Any]:
    info: dict[str, Any] = {"producer": None, "creator": None, "created": None, "modified": None,
                            "incremental_updates": 0}
    if mime != "application/pdf":
        return info
    info["incremental_updates"] = max(0, original.count(b"%%EOF") - 1)
    try:
        with pymupdf.open(stream=original, filetype="pdf") as doc:
            md = doc.metadata or {}
            info.update(producer=md.get("producer") or None, creator=md.get("creator") or None,
                        created=(md.get("creationDate") or "").removeprefix("D:") or None,
                        modified=(md.get("modDate") or "").removeprefix("D:") or None)
    except Exception:
        log.debug("could not read PDF metadata")
    return info


async def get_or_create_pack(session: AsyncSession, p: Principal, pack_id: uuid.UUID | None,
                             pack_name: str | None) -> VerificationPack:
    if pack_id:
        pack = await session.get(VerificationPack, pack_id)
        if pack is None:
            raise NotFound("pack not found")
        return pack
    pack = VerificationPack(tenant_id=p.tenant_id, created_by=p.user_id,
                            name=(pack_name or "").strip()[:200] or f"Pack {utcnow():%d-%b-%Y %H:%M}")
    session.add(pack)
    await session.flush()
    await record_audit(session, "verification.pack_created", "verification_pack", pack.id, {"name": pack.name})
    return pack


async def upload(session: AsyncSession, storage: ObjectStorage, p: Principal, pack: VerificationPack,
                 uploads: list[Upload]) -> tuple[list[VerifiedDocument], list[dict[str, str]]]:
    s = get_settings()
    scanner = get_scanner()
    docs, rejected = [], []
    try:
        expanded = _expand(uploads)
    except ValueError as e:
        raise ValidationFailed(str(e)) from e
    for up, _parent in expanded:
        mime = sniff_mime(up.data, up.content_type, up.filename)
        reason = None
        if mime is None or mime == "application/zip":
            reason = "unsupported file type (allowed: PDF, JPEG, PNG, TIFF, ZIP, TXT)"
        elif mime == "text/plain" and not looks_like_mt700(up.data.decode("utf-8", errors="replace")):
            reason = "text files are accepted only as a SWIFT MT700 credit"
        elif len(up.data) > s.max_upload_mb * 1024 * 1024:
            reason = f"larger than {s.max_upload_mb} MB"
        elif await scanner.scan(up.data) == "infected":
            reason = "malware detected"
        pdf = b""
        if reason is None:
            try:
                pdf = to_pdf(up.data, mime)  # type: ignore[arg-type]
                pages = page_count(pdf)
            except Exception as e:
                reason = f"file could not be opened ({type(e).__name__})"
        if reason:
            rejected.append({"filename": up.filename, "reason": reason})
            continue
        key = object_key(p.tenant_id, "verification", str(pack.id), f"{uuid.uuid4().hex}.pdf")
        await storage.put(key, pdf, "application/pdf")
        info = pdf_info(up.data, mime)  # type: ignore[arg-type]
        info.update(mime=mime, size_bytes=len(up.data), sha256=hashlib.sha256(up.data).hexdigest())
        d = VerifiedDocument(tenant_id=p.tenant_id, pack_id=pack.id, filename=up.filename[:255], storage_key=key,
                             mime=mime or "application/pdf", size_bytes=len(up.data), sha256=info["sha256"],
                             file_page_count=pages, page_from=1, page_to=pages, status="queued", file_info=info,
                             created_by=p.user_id)
        session.add(d)
        docs.append(d)
    await session.flush()
    for d in docs:
        await record_audit(session, "verification.uploaded", "verified_document", d.id,
                           {"pack_id": str(pack.id), "filename": d.filename, "sha256": d.sha256})
    return docs, rejected


# ---------------------------------------------------------------- processing
def _layout_json(pages: list[LayoutPage]) -> list[dict[str, Any]]:
    return [{"page_no": pg.page_no, "width_pt": pg.width_pt, "height_pt": pg.height_pt,
             "text_source": pg.text_source, "engine": pg.engine, "mean_confidence": round(pg.mean_confidence, 3),
             "lines": [{"key": ln.key, "text": ln.text, "bbox": list(ln.bbox), "confidence": round(ln.confidence, 3)}
                       for ln in pg.lines]} for pg in pages]


def _label(name: str) -> str:
    base = name.split(".")[-1].replace("_", " ")
    if name.startswith("line_items["):
        idx = int(name[len("line_items["):name.index("]")]) + 1
        return f"Line {idx}: {base}"
    return base[:1].upper() + base[1:]


_AMOUNT_FIELDS = ("total_amount", "amount", "insured_amount", "max_value", "max_amount")
_PARTY_FIELDS = ("seller_name", "applicant_name", "trade_name", "company_name", "importer_name", "shipper",
                 "insured_party", "exporter", "requested_by", "drawer", "issuer_name")


def _key_fields(model: Any) -> dict[str, Any]:
    def first(names: tuple[str, ...]) -> Evidenced[Any] | None:
        for n in names:
            v = getattr(model, n, None)
            if isinstance(v, Evidenced) and v.present:
                return v
        return None

    amount = first(_AMOUNT_FIELDS)
    party = first(_PARTY_FIELDS)
    cur = getattr(model, "currency", None)
    return {"document_number": model.document_number.raw,
            "issue_date": model.issue_date.value.isoformat() if model.issue_date.value else None,
            "amount": f"{amount.value:,.2f}" if amount and isinstance(amount.value, Decimal) else
            (amount.raw if amount else None),
            "currency": cur.value if isinstance(cur, Evidenced) else None,
            # name only: printed party blocks often include address / e-mail / phone on the following lines
            "party": party.raw.split("\n")[0].split(",")[0].strip()[:120] if party and party.raw else None}


@dataclass
class _Reading:
    """Everything read from one file, computed outside any DB transaction (OCR and LLM calls are slow)."""

    layout: Any
    segments: list[Any]
    extractions: list[Any]  # ExtractionResult, or None for 'other'; aligned with ``segments``


async def _set_stage(doc_id: uuid.UUID, stage: str) -> None:
    """Commit the current pipeline step at once so the UI can show it while the document is being processed."""
    async with session_scope() as session:
        await session.execute(update(VerifiedDocument).where(VerifiedDocument.id == doc_id)
                              .values(stage=stage, stage_at=utcnow()))


async def _read_file(svc: Any, p: Principal, doc_id: uuid.UUID, storage_key: str) -> _Reading:
    """OCR + split + classify + extract one uploaded file."""
    await _set_stage(doc_id, "reading")
    layout = await svc.ocr.analyze(await svc.storage.get(storage_key))
    if mt := _read_mt700(layout):
        await _set_stage(doc_id, "extracting")
        return mt
    await _set_stage(doc_id, "classifying")
    # every LLM call is tagged with the uploaded document it was made for (llm_calls.transaction_id)
    segs = segment(await classify_pages(svc.gateway, layout, redaction_level=p.redaction_level,
                                        transaction_id=doc_id)) or []
    await _set_stage(doc_id, "extracting")
    extractions = [None if seg.doc_type == DocType.OTHER else
                   await extract_document(svc.gateway, seg.doc_type, layout, seg.page_from, seg.page_to,
                                          redaction_level=p.redaction_level, transaction_id=doc_id)
                   for seg in segs]
    return _Reading(layout, segs, extractions)


def _read_mt700(layout: LayoutDocument) -> _Reading | None:
    """A SWIFT MT700 is the issued credit: read it field by field with the deterministic parser, never an LLM."""
    text = "\n".join(pg.text for pg in layout.pages)
    if not looks_like_mt700(text):
        return None
    lines = [SrcLine(ln.key, pg.page_no, ln.bbox, ln.text) for pg in layout.pages for ln in pg.lines]
    credit = parse_mt700(lines)
    last = max((pg.page_no for pg in layout.pages), default=1)
    return _Reading(layout, [Segment(DocType.DOCUMENTARY_CREDIT, 1, last, 1.0, "swift")],
                    [ExtractionResult(document=credit, call_id=None, cost_usd=0.0)])


def _field_label(doc_type: str, path: str) -> str:
    """MT700 fields are labelled with their SWIFT tag, e.g. '32B Amount'."""
    if doc_type == DocType.DOCUMENTARY_CREDIT.value and path in FIELD_TAGS:
        return f"{FIELD_TAGS[path]} {_label(path)}"
    return _label(path)


def _apply_reading(svc: Any, row: VerifiedDocument, reading: _Reading, session: AsyncSession
                   ) -> list[VerifiedDocument]:
    """Store what was read on the row (and on new rows for further documents in the same file)."""
    settings = get_settings()
    layout = reading.layout
    rows: list[VerifiedDocument] = []
    for i, (seg, res) in enumerate(zip(reading.segments, reading.extractions, strict=True)):
        if i == 0:
            d = row
        else:
            d = VerifiedDocument(tenant_id=row.tenant_id, pack_id=row.pack_id, filename=row.filename,
                                 storage_key=row.storage_key, mime=row.mime, size_bytes=row.size_bytes,
                                 sha256=row.sha256, file_page_count=row.file_page_count, file_info=row.file_info,
                                 created_by=row.created_by, status="processing", stage="checking",
                                 stage_at=utcnow())
            session.add(d)
        pages = [pg for pg in layout.pages if seg.page_from <= pg.page_no <= seg.page_to]
        d.page_from, d.page_to = seg.page_from, seg.page_to
        d.doc_type, d.doc_type_confidence = seg.doc_type.value, round(seg.confidence, 3)
        d.ocr = _layout_json(pages)
        sources = {pg.text_source for pg in pages}
        d.file_info = {**row.file_info, "text_source": sources.pop() if len(sources) == 1 else "mixed",
                       "ocr_engine": ",".join(sorted({pg.engine for pg in pages})),
                       # a scanned page nothing was read from has no OCR confidence, not a perfect one
                       "ocr_confidence": round(min((pg.mean_confidence if pg.lines or pg.text_source == "native"
                                                    else 0.0 for pg in pages), default=1.0), 3)}
        if res is None:
            d.extracted = model_for(seg.doc_type)(doc_type=DocType.OTHER).model_dump(mode="json")
            d.extraction = None
        else:
            d.extracted = res.document.model_dump(mode="json")
            if res.call_id is None:  # read by rules (SWIFT parser), not by a model
                d.extraction = {"provider": "swift", "model": "mt700-parser", "call_id": None}
            else:
                prov = svc.gateway.routes.get("extraction", "mock:mock").split(":", 1)
                d.extraction = {"provider": prov[0], "model": prov[-1], "call_id": str(res.call_id)}
            d.fields = [{"name": path, "label": _field_label(d.doc_type, path), "raw": e.raw, "value": jsonable(e.value),
                         "page_no": e.page_no, "bbox": list(e.bbox) if e.bbox else None,
                         "confidence": round(e.confidence, 3), "grounding_score": round(e.grounding_score, 3),
                         "needs_review": bool(e.raw) and e.confidence < settings.field_review_confidence}
                        for path, e in flatten_fields(res.document) if e.raw is not None or e.value not in (None,
                                                                                                          False)]
        d.manual_checks = [m.as_dict() for m in manual_checks_for(seg.doc_type)]
        rows.append(d)
    return rows


def _screening_fn(svc: Any):  # type: ignore[no-untyped-def]
    def run(subjects: list[tuple[str, str, str]]) -> list[dict[str, Any]]:
        hits = screen([Subject(t, v, f) for t, v, f in subjects], svc.sanctions)
        return [{"subject_type": h.subject.type, "subject": h.subject.value, "matched": h.matched_name,
                 "list": h.list_source, "score": h.score, "field": h.subject.source} for h in hits]

    return run


def _vdoc(d: VerifiedDocument, duplicates: dict[str, list[str]]) -> VDoc:
    model = model_for(d.doc_type).model_validate(d.extracted or {"doc_type": d.doc_type})
    text = "\n".join(ln["text"] for pg in d.ocr for ln in pg["lines"])
    fi = d.file_info or {}
    return VDoc(id=str(d.id), filename=d.filename + (f" p.{d.page_from}" if d.file_page_count > 1 else ""),
                doc_type=DocType(d.doc_type), model=model, text=text, doc_type_confidence=d.doc_type_confidence,
                page_from=d.page_from, sha256=d.sha256, text_source=fi.get("text_source", "native"),
                ocr_confidence=fi.get("ocr_confidence", 1.0), pdf_incremental_updates=fi.get("incremental_updates", 0),
                pdf_created=fi.get("created"), pdf_modified=fi.get("modified"),
                duplicate_of=duplicates.get(d.sha256, []))


async def evaluate_pack(session: AsyncSession, svc: Any, pack_id: uuid.UUID) -> None:
    """Run the rulebook over every extracted document of the pack and store verdicts."""
    rows = (await session.execute(select(VerifiedDocument).where(
        VerifiedDocument.pack_id == pack_id, VerifiedDocument.extracted.is_not(None),
        VerifiedDocument.status.not_in(["failed"])))).scalars().all()
    if not rows:
        return
    shas = {r.sha256 for r in rows}
    dup_rows = (await session.execute(select(VerifiedDocument.sha256, VerifiedDocument.filename,
                                             VerificationPack.name)
                                      .join(VerificationPack, VerificationPack.id == VerifiedDocument.pack_id)
                                      .where(VerifiedDocument.sha256.in_(shas),
                                             VerifiedDocument.pack_id != pack_id))).all()
    duplicates: dict[str, list[str]] = {}
    for sha, fn, pname in dup_rows:
        duplicates.setdefault(sha, []).append(f"{fn} (pack '{pname}')")
    # The presentation is complete when its last document arrives (UCP 600 14(b) counts from the day after).
    received = [r.created_at for r in rows if r.created_at is not None]
    ctx = PackContext(docs=[_vdoc(r, duplicates) for r in rows], today=date.today(),
                      training_mode=get_settings().verification_training_mode, screening=_screening_fn(svc),
                      presented_on=max(received).date() if received else None)
    verdicts = run_pack(ctx)
    models = {d.id: d.model for d in ctx.docs}
    now = utcnow()
    for r in rows:
        v = verdicts[str(r.id)]
        r.results = [x.as_dict() for x in v.results]
        r.status, r.score, r.counts, r.headline = v.status, v.score, v.counts, v.headline
        r.key_fields = _key_fields(models[str(r.id)])
        r.rulebook_version, r.verified_at = RULEBOOK_VERSION, now
        r.stage, r.stage_at = "done", now


async def process_pack(pack_id: uuid.UUID, principal: Principal) -> None:
    token = set_principal(principal)
    svc = get_services()
    bucket = start_call_collection()
    try:
        async with session_scope() as session:
            queued = (await session.execute(select(VerifiedDocument).where(
                VerifiedDocument.pack_id == pack_id, VerifiedDocument.status == "queued")
                .order_by(VerifiedDocument.created_at, VerifiedDocument.filename))).scalars().all()
            for r in queued:
                r.status, r.stage, r.stage_at = "processing", "queued", utcnow()
            ids = [r.id for r in queued]
        quota_hit: str | None = None
        for doc_id in ids:  # one transaction per file: a failure affects only that file
            if quota_hit:  # don't burn minutes of retries per file once the provider's quota is exhausted
                async with session_scope() as session:
                    row = await session.get(VerifiedDocument, doc_id)
                    if row is not None and row.extracted is None:
                        row.status, row.error = "failed", quota_hit
                continue
            try:
                async with session_scope() as session:
                    row = await session.get(VerifiedDocument, doc_id)
                    assert row is not None
                    needs_reading, storage_key = row.extracted is None, row.storage_key
                # already-extracted documents (resume / re-run) are not read again
                reading = await _read_file(svc, principal, doc_id, storage_key) if needs_reading else None
                await _set_stage(doc_id, "checking")
                async with session_scope() as session:
                    row = await session.get(VerifiedDocument, doc_id)
                    assert row is not None
                    if reading is not None:
                        _apply_reading(svc, row, reading, session)
                    row.error = None
                    await flush_calls(session, svc.storage, bucket)
                    await session.flush()
                    # show verdicts progressively: re-check the pack after every file (rules are cheap)
                    await evaluate_pack(session, svc, pack_id)
            except Exception as e:
                log.exception("verification extraction failed")
                msg = str(e)
                if _is_quota_error(msg):
                    quota_hit = ("AI provider quota / rate limit reached - not processed. Click 'Re-run checks' "
                                 "later (or switch AI provider) to retry.")
                    msg = quota_hit + " Detail: " + msg[:300]
                async with session_scope() as session:
                    row = await session.get(VerifiedDocument, doc_id)
                    if row is not None:
                        row.status, row.error = "failed", msg[:1500]
                    await flush_calls(session, svc.storage, bucket)
        async with session_scope() as session:
            await evaluate_pack(session, svc, pack_id)
            await record_audit(session, "verification.pack_checked", "verification_pack", pack_id,
                               {"files": len(ids), "rulebook": RULEBOOK_VERSION})
    finally:
        reset_principal(token)


def _is_quota_error(msg: str) -> bool:
    m = msg.upper()
    return "429" in m or "RESOURCE_EXHAUSTED" in m or "QUOTA" in m or "RATE LIMIT" in m


async def reverify_pack(pack_id: uuid.UUID, principal: Principal) -> None:
    """Re-run the rulebook; documents whose reading/extraction failed earlier (e.g. quota) are retried first."""
    token = set_principal(principal)
    try:
        async with session_scope() as session:
            failed = (await session.execute(select(VerifiedDocument).where(
                VerifiedDocument.pack_id == pack_id, VerifiedDocument.status == "failed"))).scalars().all()
            for r in failed:
                r.status, r.error, r.stage = "queued", None, "queued"
            retry = bool(failed)
            if not retry:
                await evaluate_pack(session, get_services(), pack_id)
            await record_audit(session, "verification.pack_rechecked", "verification_pack", pack_id,
                               {"rulebook": RULEBOOK_VERSION, "retried_documents": len(failed)})
    finally:
        reset_principal(token)
    if retry:
        await process_pack(pack_id, principal)


async def retry_document(session: AsyncSession, p: Principal, doc_id: uuid.UUID) -> uuid.UUID:
    """Reset one document so it is read again from scratch (OCR + AI extraction), then re-checked with its pack.

    A multi-document PDF is re-read as a whole file: its other parts are removed and recreated by the split.
    Returns the pack id to process.
    """
    d = await session.get(VerifiedDocument, doc_id)
    if d is None:
        raise NotFound("document not found")
    if d.status in ACTIVE:
        raise ValidationFailed("document is already being processed")
    parts = (await session.execute(select(VerifiedDocument).where(
        VerifiedDocument.pack_id == d.pack_id, VerifiedDocument.storage_key == d.storage_key)
        .order_by(VerifiedDocument.page_from, VerifiedDocument.created_at))).scalars().all()
    head = parts[0]
    for extra in parts[1:]:
        await session.delete(extra)
    head.status, head.error, head.stage = "queued", None, "queued"
    head.page_from, head.page_to = 1, head.file_page_count
    head.doc_type, head.doc_type_confidence = "other", 0.0
    head.extracted, head.extraction, head.ocr, head.fields, head.results = None, None, [], [], []
    head.score, head.counts, head.headline, head.key_fields, head.verified_at = None, {}, None, {}, None
    await record_audit(session, "verification.retry_requested", "verified_document", head.id,
                       {"filename": head.filename, "parts_removed": len(parts) - 1})
    return d.pack_id


async def _drop_files(session: AsyncSession, storage: ObjectStorage, keys: set[str]) -> None:
    """Delete stored files no remaining document points at (one PDF can back several logical documents)."""
    if not keys:
        return
    still = set((await session.execute(select(VerifiedDocument.storage_key).where(
        VerifiedDocument.storage_key.in_(keys)))).scalars())
    for key in keys - still:
        try:
            await storage.delete(key)
        except Exception:  # a missing object must not block removing the record
            log.warning("could not delete stored file %s", key, exc_info=True)


async def delete_document(session: AsyncSession, storage: ObjectStorage, p: Principal, doc_id: uuid.UUID
                          ) -> uuid.UUID:
    """Remove one document from its pack and re-check the documents left. Returns the pack id."""
    d = await session.get(VerifiedDocument, doc_id)
    if d is None:
        raise NotFound("document not found")
    if d.status in ACTIVE:
        raise ValidationFailed("document is being processed - wait for it to finish before deleting it")
    pack_id, key = d.pack_id, d.storage_key
    await record_audit(session, "verification.document_deleted", "verified_document", d.id,
                       {"pack_id": str(pack_id), "filename": d.filename, "sha256": d.sha256,
                        "pages": [d.page_from, d.page_to], "doc_type": d.doc_type, "status": d.status})
    await session.delete(d)
    await session.flush()
    await _drop_files(session, storage, {key})
    await evaluate_pack(session, get_services(), pack_id)  # e.g. a document the credit calls for is now missing
    return pack_id


async def delete_pack(session: AsyncSession, storage: ObjectStorage, p: Principal, pack_id: uuid.UUID) -> int:
    """Remove a pack with all its documents and stored files. Returns how many documents were removed."""
    pack = await session.get(VerificationPack, pack_id)
    if pack is None:
        raise NotFound("pack not found")
    rows = (await session.execute(select(VerifiedDocument).where(VerifiedDocument.pack_id == pack_id))).scalars().all()
    if any(r.status in ACTIVE for r in rows):
        raise ValidationFailed("documents of this pack are being processed - wait for them to finish before deleting it")
    await record_audit(session, "verification.pack_deleted", "verification_pack", pack.id,
                       {"name": pack.name, "documents": len(rows), "filenames": sorted({r.filename for r in rows})})
    keys = {r.storage_key for r in rows}
    for r in rows:
        await session.delete(r)
    await session.delete(pack)
    await session.flush()
    await _drop_files(session, storage, keys)
    return len(rows)


async def resume_interrupted() -> int:
    """After an API restart (inline mode), documents left 'processing' by the old process are re-queued and run."""
    from te_core.models import Tenant
    from te_core.tenancy import system_principal

    sm_rows: list[tuple[uuid.UUID, uuid.UUID, str]] = []
    async with session_scope() as session:  # no principal: sees all tenants (startup maintenance)
        stuck = (await session.execute(select(VerifiedDocument).where(
            VerifiedDocument.status.in_(ACTIVE)))).scalars().all()
        for r in stuck:
            r.status, r.stage = "queued", "queued"
        packs = {(r.tenant_id, r.pack_id) for r in stuck}
        for tid, pid in packs:
            t = await session.get(Tenant, tid)
            sm_rows.append((tid, pid, t.redaction_level if t else "pii"))
    for tid, pid, level in sm_rows:
        try:
            await process_pack(pid, system_principal(tid, level))
        except Exception:
            log.exception("resuming verification pack failed")
    return len(sm_rows)


async def review(session: AsyncSession, p: Principal, doc_id: uuid.UUID, decision: str, note: str
                 ) -> VerifiedDocument:
    d = await session.get(VerifiedDocument, doc_id)
    if d is None:
        raise NotFound("document not found")
    if decision not in ("verified", "suspicious"):
        raise ValidationFailed("decision must be verified or suspicious")
    if not note.strip():
        raise ValidationFailed("a note is required")
    before = {"system": d.status, "decision": d.review_decision}
    d.review_decision, d.review_note, d.reviewed_by, d.reviewed_at = decision, note.strip(), p.email, utcnow()
    await record_audit(session, "verification.reviewed", "verified_document", d.id,
                       {"before": before, "decision": decision, "note": note.strip()})
    return d


async def pack_counts(session: AsyncSession, pack_ids: list[uuid.UUID]) -> dict[uuid.UUID, dict[str, int]]:
    out: dict[uuid.UUID, dict[str, int]] = {pid: {"documents": 0, "verified": 0, "suspicious": 0, "processing": 0,
                                                  "failed": 0} for pid in pack_ids}
    if not pack_ids:
        return out
    for pid, status, n in (await session.execute(
            select(VerifiedDocument.pack_id, VerifiedDocument.status, func.count())
            .where(VerifiedDocument.pack_id.in_(pack_ids))
            .group_by(VerifiedDocument.pack_id, VerifiedDocument.status))).all():
        c = out[pid]
        c["documents"] += n
        key = "processing" if status in ACTIVE else status
        if key in c:
            c[key] += n
    return out


def doc_type_label(t: str) -> str:
    try:
        return DOC_TYPE_LABELS[DocType(t)]
    except ValueError:
        return t


__all__ = ["evaluate_pack", "get_or_create_pack", "pack_counts", "process_pack", "reverify_pack", "review",
           "upload"]
