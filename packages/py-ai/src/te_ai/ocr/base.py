"""OCR provider protocol. Every engine returns the engine-independent ``LayoutDocument``."""
from __future__ import annotations

from typing import Protocol

from te_domain.layout import LayoutDocument


class OcrProvider(Protocol):
    name: str

    async def analyze(self, pdf_bytes: bytes, pages: list[int] | None = None) -> LayoutDocument:
        """Analyze a PDF (images are converted to PDF first). ``pages`` = 1-based subset to OCR."""
        ...


def line_key(page_no: int, line_no: int) -> str:
    return f"p{page_no}-l{line_no:03d}"
