"""Grounding: verify in code that an LLM-extracted value is really printed on the cited lines.

This is the main anti-hallucination control. The LLM never supplies coordinates; we derive page and bbox from
the OCR lines that actually contain the value. Values that cannot be found anywhere get grounding_score 0 and
are forced to human review.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

from te_domain.common import BBox
from te_domain.layout import LayoutDocument, Line


def _norm(s: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", s.upper())


@dataclass
class Grounding:
    score: float
    page_no: int | None
    bbox: BBox | None
    line_keys: list[str]
    note: str | None = None


def union_bbox(lines: list[Line]) -> BBox | None:
    if not lines:
        return None
    return (min(ln.bbox[0] for ln in lines), min(ln.bbox[1] for ln in lines),
            max(ln.bbox[2] for ln in lines), max(ln.bbox[3] for ln in lines))


def _score(value: str, text: str) -> float:
    v, t = _norm(value), _norm(text)
    if not v:
        return 0.0
    if v in t:
        return 1.0
    if len(v) < 4:
        return 0.0
    m = SequenceMatcher(None, v, t, autojunk=False).find_longest_match(0, len(v), 0, len(t))
    return round(m.size / len(v), 3)


def ground(raw: str | None, cited: list[str], layout: LayoutDocument, *, page_range: tuple[int, int] | None = None
           ) -> Grounding:
    if not raw:
        return Grounding(score=0.0, page_no=None, bbox=None, line_keys=[])
    parts = [p.strip() for p in raw.split("\n") if p.strip()]
    if len(parts) > 1:
        # multi-line value (address, names, goods): each printed line may be separated by labels on the page
        whole = _ground_one(raw, cited, layout, page_range)
        if whole.score >= 0.9:
            return whole
        pieces = [_ground_one(p, cited, layout, page_range) for p in parts]
        found = [g for g in pieces if g.page_no is not None]
        if found:
            page = found[0].page_no
            same_page = [g for g in found if g.page_no == page]
            boxes = [g.bbox for g in same_page if g.bbox]
            bbox = (min(b[0] for b in boxes), min(b[1] for b in boxes), max(b[2] for b in boxes),
                    max(b[3] for b in boxes)) if boxes else None
            return Grounding(score=round(min(g.score for g in pieces), 3), page_no=page, bbox=bbox,
                             line_keys=[k for g in found for k in g.line_keys],
                             note="multi-line value grounded line by line")
        return whole
    return _ground_one(raw, cited, layout, page_range)


def _ground_one(raw: str, cited: list[str], layout: LayoutDocument, page_range: tuple[int, int] | None
                ) -> Grounding:
    index = layout.lines_by_key()
    cited_lines = [(index[k][0], index[k][1]) for k in cited if k in index]
    if cited_lines:
        text = " ".join(ln.text for _, ln in cited_lines)
        score = _score(raw, text)
        if score >= 0.9:
            # keep only cited lines that actually contribute (tighter bbox)
            used = [ln for _, ln in cited_lines if _score(ln.text, raw) > 0.3 or _score(raw, ln.text) > 0.3] or \
                [ln for _, ln in cited_lines]
            page = cited_lines[0][0]
            return Grounding(score=score, page_no=page, bbox=union_bbox([ln for ln in used]),
                             line_keys=[ln.key for ln in used])
    # citation missing or wrong: search the document ourselves (single line, then adjacent pairs)
    best: tuple[float, int, list[Line]] = (0.0, 0, [])
    for p in layout.pages:
        if page_range and not page_range[0] <= p.page_no <= page_range[1]:
            continue
        for i in range(len(p.lines)):
            for window in (p.lines[i:i + 1], p.lines[i:i + 2], p.lines[i:i + 3]):
                s = _score(raw, " ".join(w.text for w in window))
                if s > best[0] or (s == best[0] and s > 0 and len(window) < len(best[2])):
                    best = (s, p.page_no, list(window))
            if best[0] == 1.0 and len(best[2]) == 1:
                break
    score, page, lines = best
    if score >= 0.9:
        return Grounding(score=round(score * 0.9, 3), page_no=page, bbox=union_bbox(lines),
                         line_keys=[ln.key for ln in lines], note="citation corrected by grounding")
    return Grounding(score=score * 0.5, page_no=None, bbox=None, line_keys=[], note="value not found in document")
