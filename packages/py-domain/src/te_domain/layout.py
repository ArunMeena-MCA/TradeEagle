"""OCR / layout output model, independent of the OCR engine that produced it."""
from __future__ import annotations

from pydantic import Field

from te_domain.common import BBox, Model


class Line(Model):
    key: str  # stable citation id, e.g. "p1-l007"
    text: str
    bbox: BBox
    confidence: float = 1.0
    handwritten: bool = False


class LayoutPage(Model):
    page_no: int  # 1-based
    width_pt: float
    height_pt: float
    rotation: int = 0
    text_source: str = "native"  # native | scanned
    engine: str = "native"
    lines: list[Line] = Field(default_factory=list)
    mean_confidence: float = 1.0
    cost_usd: float = 0.0
    quality: dict[str, object] = Field(default_factory=dict)

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)


class LayoutDocument(Model):
    pages: list[LayoutPage] = Field(default_factory=list)

    def lines_by_key(self) -> dict[str, tuple[int, Line]]:
        return {ln.key: (p.page_no, ln) for p in self.pages for ln in p.lines}

    def render_for_llm(self, page_from: int = 1, page_to: int | None = None) -> str:
        """Line-numbered text the LLM must cite from: ``[p1-l003] INVOICE NO. 123``."""
        out: list[str] = []
        for p in self.pages:
            if p.page_no < page_from or (page_to is not None and p.page_no > page_to):
                continue
            out.append(f"=== PAGE {p.page_no} ===")
            out.extend(f"[{ln.key}] {ln.text}" for ln in p.lines)
        return "\n".join(out)
