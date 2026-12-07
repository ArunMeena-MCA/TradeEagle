"""Page classification and document segmentation.

Tier 1 (free): title rules - unambiguous titles skip the LLM.
Tier 2: small fast model (route ``classification``) per remaining page.
Pages are then grouped into logical documents (a file may contain several documents).
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass

from te_domain.documents import DocType
from te_domain.layout import LayoutDocument

from te_ai.heuristics import classify_title
from te_ai.llm.gateway import LLMGateway


@dataclass
class PageClass:
    page_no: int
    doc_type: DocType
    confidence: float
    source: str  # rule | llm | none
    is_continuation: bool = False
    call_id: uuid.UUID | None = None


@dataclass
class Segment:
    doc_type: DocType
    page_from: int
    page_to: int
    confidence: float
    source: str
    call_id: uuid.UUID | None = None


async def classify_pages(gateway: LLMGateway, layout: LayoutDocument, *, redaction_level: str = "pii",
                         transaction_id: uuid.UUID | None = None) -> list[PageClass]:
    out: list[PageClass] = []
    prev = "none"
    for page in layout.pages:
        if not page.lines:
            out.append(PageClass(page.page_no, DocType.OTHER, 0.0, "none"))
            continue
        doc_type, conf, _ = classify_title(page)
        if conf >= 0.95:
            out.append(PageClass(page.page_no, doc_type, conf, "rule"))
            prev = doc_type.value
            continue
        res = await gateway.run("classify.page", {
            "previous_type": prev, "page_no": str(page.page_no),
            "page_text": "\n".join(f"[{ln.key}] {ln.text}" for ln in page.lines[:80]),
        }, redaction_level=redaction_level, transaction_id=transaction_id)
        d = res.data
        pc = PageClass(page.page_no, DocType(d["doc_type"]), float(d["confidence"]), "llm",
                       bool(d["is_continuation"]), res.call_id)
        out.append(pc)
        prev = pc.doc_type.value
    return out


def segment(pages: list[PageClass]) -> list[Segment]:
    segs: list[Segment] = []
    for pc in pages:
        if segs and (pc.is_continuation or pc.source == "none" or
                     (pc.doc_type == segs[-1].doc_type and pc.source == "llm" and pc.confidence < 0.8) or
                     # an unrecognised untitled page right after a real document is most likely its next page
                     (pc.doc_type == DocType.OTHER and pc.confidence < 0.6 and segs[-1].doc_type != DocType.OTHER)):
            segs[-1].page_to = pc.page_no
            continue
        segs.append(Segment(pc.doc_type, pc.page_no, pc.page_no, pc.confidence, pc.source, pc.call_id))
    return segs
