"""PDF text-layer extraction with PyMuPDF (CPU, free, exact) plus delegation of scanned pages to a cloud OCR.

Digital PDFs (most invoices, many B/Ls) have a text layer: we read it directly - zero cost and no OCR errors.
Pages with no usable text layer are sent to ``scanned_ocr`` (Azure Document Intelligence in prod).
"""
from __future__ import annotations

import asyncio
import io

import pymupdf
from te_domain.layout import LayoutDocument, LayoutPage, Line

from te_ai.ocr.base import OcrProvider, line_key

MIN_NATIVE_CHARS = 40


def text_to_pdf(data: bytes) -> bytes:
    """Render plain text (e.g. a SWIFT MT700) line by line in a monospaced font: one text line = one PDF line, so
    the text layer is read back exactly and every value can be highlighted where it is printed."""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    text = text.replace("\r\n", "\n").replace("\r", "\n").expandtabs(4)
    rows: list[str] = []
    for line in text.split("\n"):
        line = line.rstrip()
        while len(line) > 95:  # A4 at 8.5 pt Courier holds ~100 characters
            rows.append(line[:95])
            line = line[95:]
        rows.append(line)
    out = pymupdf.open()
    size, lead, top, left = 8.5, 12.0, 48.0, 36.0
    per_page = int((842 - 2 * top) // lead)
    for start in range(0, max(1, len(rows)), per_page):
        page = out.new_page(width=595, height=842)
        y = top
        for row in rows[start:start + per_page]:
            if row.strip():
                page.insert_text((left, y), row, fontname="cour", fontsize=size)
            y += lead
    buf = io.BytesIO()
    out.save(buf)
    return buf.getvalue()


def to_pdf(data: bytes, mime: str) -> bytes:
    """Convert images (JPEG/PNG/TIFF, multi-page TIFF) and plain text to PDF so the rest of the pipeline sees one
    format."""
    if mime == "application/pdf":
        return data
    if mime == "text/plain":
        return text_to_pdf(data)
    src = pymupdf.open(stream=data, filetype=mime.split("/")[-1])
    out = pymupdf.open()
    for page in src:
        pix = page.get_pixmap(dpi=200)
        p = out.new_page(width=page.rect.width, height=page.rect.height)
        p.insert_image(p.rect, pixmap=pix)
    buf = io.BytesIO()
    out.save(buf)
    return buf.getvalue()


def page_count(pdf: bytes) -> int:
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        return int(doc.page_count)


def render_page_png(pdf: bytes, page_no: int, dpi: int = 150) -> bytes:
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        return bytes(doc[page_no - 1].get_pixmap(dpi=dpi).tobytes("png"))


def _native_pages(pdf: bytes) -> list[LayoutPage]:
    pages: list[LayoutPage] = []
    with pymupdf.open(stream=pdf, filetype="pdf") as doc:
        for idx, page in enumerate(doc, start=1):
            w, h = page.rect.width, page.rect.height
            rows: list[tuple[float, float, float, float, str]] = []
            for block in page.get_text("dict")["blocks"]:
                for ln in block.get("lines", []):
                    text = "".join(span["text"] for span in ln["spans"]).strip()
                    if text:
                        x0, y0, x1, y1 = ln["bbox"]
                        rows.append((x0, y0, x1, y1, text))
            rows.sort(key=lambda r: (round(r[1] / 3), r[0]))  # reading order: top-to-bottom, left-to-right
            lines = [Line(key=line_key(idx, i), text=t,
                          bbox=(max(0.0, x0 / w), max(0.0, y0 / h), min(1.0, x1 / w), min(1.0, y1 / h)))
                     for i, (x0, y0, x1, y1, t) in enumerate(rows, start=1)]
            chars = sum(len(ln.text) for ln in lines)
            pages.append(LayoutPage(page_no=idx, width_pt=w, height_pt=h, rotation=page.rotation,
                                    text_source="native" if chars >= MIN_NATIVE_CHARS else "scanned",
                                    engine="pymupdf", lines=lines if chars >= MIN_NATIVE_CHARS else []))
    return pages


class NativePdfOcr:
    name = "native"

    def __init__(self, scanned_ocr: OcrProvider | None = None) -> None:
        self.scanned_ocr = scanned_ocr

    async def analyze(self, pdf_bytes: bytes, pages: list[int] | None = None) -> LayoutDocument:
        native = await asyncio.to_thread(_native_pages, pdf_bytes)
        scanned = [p.page_no for p in native if p.text_source == "scanned"]
        if scanned and self.scanned_ocr is not None:
            ocr = await self.scanned_ocr.analyze(pdf_bytes, pages=scanned)
            by_no = {p.page_no: p for p in ocr.pages}
            native = [by_no.get(p.page_no, p) if p.text_source == "scanned" else p for p in native]
        for p in native:
            if p.text_source == "scanned" and not p.lines:
                p.quality = {"warning": "scanned page, no OCR engine configured"}
        if pages:
            native = [p for p in native if p.page_no in pages]
        return LayoutDocument(pages=native)
