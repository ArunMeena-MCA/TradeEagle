"""Document-verification rule framework.

Unlike the LC examination rules (which only raise discrepancies), verification rules also report what PASSED, so
the dashboard can explain both "why this document is verified" and "what is doubtful". Every rule:

- is a pure function ``(ctx, doc) -> Iterable[Result]`` (no I/O, no LLM), registered with ``@vrule``;
- applies to given document types (or to every document);
- may look at the other documents of the same *pack* (one trade deal) - the LC application in the pack is the
  reference for the LC terms.
"""
from __future__ import annotations

import traceback
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import StrEnum
from typing import Any

from te_domain.common import Evidenced
from te_domain.documents import BaseDoc, DocType, LcApplication

RULEBOOK_VERSION = "2026.12-v2"


class Outcome(StrEnum):
    PASS = "pass"  # noqa: S105 - outcome label, not a password
    FAIL = "fail"
    WARN = "warn"
    MANUAL = "manual"  # cannot be decided automatically: a person must check (with guidance)
    NA = "na"  # not applicable to this document / missing reference


class Sev(StrEnum):
    CRITICAL = "critical"
    MAJOR = "major"
    MINOR = "minor"
    INFO = "info"


@dataclass
class VEvidence:
    document_id: str | None = None
    filename: str | None = None
    doc_type: str | None = None
    field: str | None = None
    value: Any = None
    page_no: int | None = None
    bbox: tuple[float, float, float, float] | None = None

    def as_dict(self) -> dict[str, Any]:
        v = self.value
        if isinstance(v, Decimal):
            v = str(v)
        elif isinstance(v, date):
            v = v.isoformat()
        return {"document_id": self.document_id, "filename": self.filename, "doc_type": self.doc_type,
                "field": self.field, "value": v, "page_no": self.page_no,
                "bbox": list(self.bbox) if self.bbox else None}


@dataclass
class VResult:
    rule_id: str
    title: str
    category: str
    severity: Sev
    outcome: Outcome
    message: str
    refs: list[str] = field(default_factory=list)
    evidence: list[VEvidence] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"rule_id": self.rule_id, "title": self.title, "category": self.category,
                "severity": self.severity.value, "outcome": self.outcome.value, "message": self.message,
                "refs": self.refs, "evidence": [e.as_dict() for e in self.evidence]}


@dataclass
class VDoc:
    """A document in a pack, as seen by the rules."""

    id: str
    filename: str
    doc_type: DocType
    model: BaseDoc
    text: str = ""
    doc_type_confidence: float = 1.0
    page_from: int = 1
    sha256: str = ""
    text_source: str = "native"  # native | scanned | mixed
    ocr_confidence: float = 1.0
    pdf_incremental_updates: int = 0
    pdf_created: str | None = None
    pdf_modified: str | None = None
    duplicate_of: list[str] = field(default_factory=list)  # filenames of identical files in other packs


@dataclass
class PackContext:
    docs: list[VDoc]
    today: date = field(default_factory=date.today)
    training_mode: bool = False  # specimen marks / illustrative future dates reported as info, not failures
    screening: Callable[[list[tuple[str, str, str]]], list[dict[str, Any]]] | None = None  # (type,value,src)
    # Date the presentation was received (last document of the pack uploaded). None = unknown (tests, re-runs of
    # old packs): presentation-date rules then fall back to the draft date / latest document date.
    presented_on: date | None = None

    def of(self, *types: DocType) -> list[VDoc]:
        return [d for d in self.docs if d.doc_type in types]

    def first(self, *types: DocType) -> VDoc | None:
        found = self.of(*types)
        return found[0] if found else None

    @property
    def lc_doc(self) -> VDoc | None:
        """The reference for the credit terms: the issued credit (MT700) if present, else the LC application."""
        return self.first(DocType.DOCUMENTARY_CREDIT) or self.first(DocType.LC_APPLICATION)

    @property
    def lc(self) -> LcApplication | None:
        d = self.lc_doc
        return d.model if d is not None and isinstance(d.model, LcApplication) else None  # type: ignore[return-value]

    @property
    def lc_number(self) -> str | None:
        lc = self.lc
        if lc is not None and lc.lc_number_reference.raw:
            return lc.lc_number_reference.raw.strip()
        refs = [d.model.lc_number_reference.raw for d in self.docs if d.model.lc_number_reference.raw]
        return max(set(refs), key=refs.count).strip() if refs else None


RuleFn = Callable[[PackContext, VDoc], Iterable[VResult]]


@dataclass(frozen=True)
class VRuleMeta:
    id: str
    title: str
    category: str
    severity: Sev
    applies_to: tuple[DocType, ...] | None  # None = every document
    description: str
    refs: tuple[str, ...] = ()


@dataclass
class VRule:
    meta: VRuleMeta
    fn: RuleFn


RULEBOOK: dict[str, VRule] = {}


def vrule(id: str, title: str, *, category: str, severity: Sev, description: str,
          applies_to: Iterable[DocType] | None = None, refs: Iterable[str] = ()) -> Callable[[RuleFn], RuleFn]:
    def deco(fn: RuleFn) -> RuleFn:
        if id in RULEBOOK:
            raise ValueError(f"duplicate rule {id}")
        meta = VRuleMeta(id, title, category, severity, tuple(applies_to) if applies_to else None, description,
                         tuple(refs))
        RULEBOOK[id] = VRule(meta, fn)
        fn.meta = meta  # type: ignore[attr-defined]
        return fn

    return deco


# ---------------------------------------------------------------- result helpers used by rules
def _r(fn: RuleFn, outcome: Outcome, message: str, evidence: Iterable[VEvidence] = (),
       severity: Sev | None = None) -> VResult:
    m: VRuleMeta = fn.meta  # type: ignore[attr-defined]
    return VResult(m.id, m.title, m.category, severity or m.severity, outcome, message, list(m.refs),
                   [e for e in evidence if e is not None])


def sentence(s: str) -> str:
    """Upper-case the first letter only (str.capitalize() would lower-case party names and places)."""
    return s[:1].upper() + s[1:]


def ok(fn: RuleFn, message: str, *evidence: VEvidence) -> VResult:
    return _r(fn, Outcome.PASS, message, evidence)


def fail(fn: RuleFn, message: str, *evidence: VEvidence, severity: Sev | None = None) -> VResult:
    return _r(fn, Outcome.FAIL, message, evidence, severity)


def warn(fn: RuleFn, message: str, *evidence: VEvidence, severity: Sev | None = None) -> VResult:
    return _r(fn, Outcome.WARN, message, evidence, severity)


def manual(fn: RuleFn, message: str, *evidence: VEvidence) -> VResult:
    return _r(fn, Outcome.MANUAL, message, evidence)


def na(fn: RuleFn, message: str) -> VResult:
    return _r(fn, Outcome.NA, message)


def ev(doc: VDoc | None, field_name: str, value: Any = None) -> VEvidence | None:
    """Evidence pointing at a field of a document (page + bbox from the grounded extraction)."""
    if doc is None:
        return None
    e = getattr(doc.model, field_name, None) if "[" not in field_name else value
    if isinstance(e, Evidenced):
        return VEvidence(doc.id, doc.filename, doc.doc_type.value, field_name,
                         e.raw if e.raw is not None else e.value, e.page_no, e.bbox)
    if isinstance(value, Evidenced):
        return VEvidence(doc.id, doc.filename, doc.doc_type.value, field_name,
                         value.raw if value.raw is not None else value.value, value.page_no, value.bbox)
    return VEvidence(doc.id, doc.filename, doc.doc_type.value, field_name, value)


def val(doc: VDoc | None, field_name: str) -> Any:
    if doc is None:
        return None
    e = getattr(doc.model, field_name, None)
    return e.value if isinstance(e, Evidenced) else None


def raw(doc: VDoc | None, field_name: str) -> str | None:
    if doc is None:
        return None
    e = getattr(doc.model, field_name, None)
    return e.raw if isinstance(e, Evidenced) and e.raw else None


# ---------------------------------------------------------------- run + status
@dataclass
class DocVerdict:
    status: str  # verified | suspicious
    score: float | None
    counts: dict[str, int]
    headline: str
    results: list[VResult]


_ORDER = {Outcome.FAIL: 0, Outcome.WARN: 1, Outcome.MANUAL: 2, Outcome.PASS: 3, Outcome.NA: 4}
_SEV_ORDER = {Sev.CRITICAL: 0, Sev.MAJOR: 1, Sev.MINOR: 2, Sev.INFO: 3}
BLOCKING = {Sev.CRITICAL, Sev.MAJOR}


def verdict(results: list[VResult]) -> DocVerdict:
    results = sorted(results, key=lambda r: (_ORDER[r.outcome], _SEV_ORDER[r.severity], r.rule_id))
    failed = [r for r in results if r.outcome == Outcome.FAIL]
    warns = [r for r in results if r.outcome == Outcome.WARN]
    passed = [r for r in results if r.outcome == Outcome.PASS]
    manual_ = [r for r in results if r.outcome == Outcome.MANUAL]
    blocking = [r for r in failed + warns if r.severity in BLOCKING]
    decided = len(passed) + len(failed) + len([w for w in warns if w.severity != Sev.INFO])
    score = round(len(passed) / decided, 3) if decided else None
    if blocking:
        titles = "; ".join(dict.fromkeys(r.title for r in blocking))
        headline = f"{len(blocking)} issue(s) to resolve: {titles}"
        status = "suspicious"
    else:
        headline = f"All {len(passed)} automated checks passed" + (
            f"; {len(manual_)} manual check(s) to confirm" if manual_ else "")
        if warns:
            headline += f"; {len(warns)} minor note(s)"
        status = "verified"
    return DocVerdict(status=status, score=score,
                      counts={"passed": len(passed), "failed": len(failed), "warnings": len(warns),
                              "manual": len(manual_)}, headline=headline[:400], results=results)


def run_pack(ctx: PackContext, rule_ids: Iterable[str] | None = None) -> dict[str, DocVerdict]:
    """Run every applicable rule on every document of the pack. A crashing rule is reported, never hidden."""
    import te_rules.verification.rules  # noqa: F401  (registers the rulebook)

    wanted = set(rule_ids) if rule_ids is not None else set(RULEBOOK)
    out: dict[str, DocVerdict] = {}
    for doc in ctx.docs:
        results: list[VResult] = []
        for rid in sorted(wanted):
            rule = RULEBOOK[rid]
            if rule.meta.applies_to is not None and doc.doc_type not in rule.meta.applies_to:
                continue
            try:
                results.extend(rule.fn(ctx, doc))
            except Exception as e:
                results.append(VResult(rid, rule.meta.title, rule.meta.category, Sev.MINOR, Outcome.MANUAL,
                                       f"Rule could not be evaluated ({type(e).__name__}: {e}); check manually. "
                                       f"{traceback.format_exc(limit=1)[-200:]}", list(rule.meta.refs)))
        out[doc.id] = verdict(results)
    return out
