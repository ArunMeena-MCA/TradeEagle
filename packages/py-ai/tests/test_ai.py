from pathlib import Path

import pymupdf
import pytest
from te_ai.classify import classify_pages, segment
from te_ai.extract import extract_document
from te_ai.factory import build_gateway
from te_ai.grounding import ground
from te_ai.ocr.native import NativePdfOcr
from te_ai.pii import Redactor, restore
from te_core.config import Settings
from te_domain.documents import DocType


def test_redaction_roundtrip():
    r = Redactor("pii").redact("Contact john.doe@example.com, A/C NO: 0012 3456 7890 12, PAN ABCDE1234F. "
                               "Ship 50,000 KGS HS 5503.20 to ACME TEXTILES.")
    assert "john.doe@example.com" not in r.text and "ABCDE1234F" not in r.text
    assert "50,000 KGS" in r.text and "5503.20" in r.text and "ACME TEXTILES" in r.text
    assert restore(r.text, r.mapping).startswith("Contact john.doe@example.com")
    assert r.summary["EMAIL"] == 1


def test_redaction_none_level_is_noop():
    assert Redactor("none").redact("a@b.com").text == "a@b.com"


SAMPLES = Path(__file__).resolve().parents[3] / "samples" / "lc_docs"


def _two_page_pack() -> bytes:
    out = pymupdf.open()
    for name in ("06_Commercial_Invoice.pdf", "08_Bill_of_Lading_Sea.pdf"):
        with pymupdf.open(SAMPLES / name) as src:
            out.insert_pdf(src)
    return out.tobytes()


@pytest.fixture(scope="module")
def layout():
    import asyncio

    return asyncio.run(NativePdfOcr().analyze(_two_page_pack()))


def test_native_layout(layout):
    assert len(layout.pages) == 2
    first = layout.pages[0]
    assert first.text_source == "native"
    assert any(line.text == "COMMERCIAL INVOICE" for line in first.lines)
    x0, y0, x1, y1 = first.lines[0].bbox
    assert 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1


def test_grounding_corrects_wrong_citation(layout):
    g = ground("SAMPLE OCEAN LINES", ["p1-l001"], layout)
    assert g.score > 0.8 and g.page_no == 2 and g.note == "citation corrected by grounding"
    assert ground("NOT ON THE PAGE AT ALL", [], layout).score < 0.5


async def test_classify_and_extract_offline(layout):
    gw = build_gateway(Settings(llm_provider_default="mock"))
    segs = segment(await classify_pages(gw, layout))
    assert [(s.doc_type, s.page_from, s.page_to) for s in segs] == [(DocType.COMMERCIAL_INVOICE, 1, 1),
                                                                    (DocType.BILL_OF_LADING, 2, 2)]
    inv = (await extract_document(gw, DocType.COMMERCIAL_INVOICE, layout, 1, 1)).document
    assert inv.incoterm.value == "CIF"
    assert str(inv.net_weight.value) == "3900"
    assert inv.net_weight.page_no == 1 and inv.net_weight.bbox is not None
    bl = (await extract_document(gw, DocType.BILL_OF_LADING, layout, 2, 2)).document
    assert bl.lc_number_reference.raw == "ILC-2026-000101"
    assert bl.container_numbers.raw == "SMPU1234560"
