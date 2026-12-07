"""Screening engine: collect subjects from the LC + documents, match them, score and classify hits."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from rapidfuzz import fuzz, process
from te_domain.normalize import normalize_name, normalize_text

from te_screening.lists import SanctionList


@dataclass
class ScreeningConfig:
    name_threshold: float = 88.0  # rapidfuzz score 0-100
    high_risk_countries: frozenset[str] = frozenset({"IRAN", "NORTH KOREA", "DPRK", "SYRIA", "CUBA", "CRIMEA",
                                                     "MYANMAR", "RUSSIA", "BELARUS"})
    dual_use_keywords: tuple[str, ...] = ("CENTRIFUGE", "MARAGING STEEL", "UAV", "DRONE", "NIGHT VISION",
                                          "THERMAL IMAGING", "CARBON FIBRE PREPREG", "ENCRYPTION MODULE",
                                          "NUCLEAR", "MISSILE", "EXPLOSIVE", "TITANIUM ALLOY", "GYROSCOPE")
    # reference unit prices for TBML price checks: HS6 / keyword -> (currency, unit, low, high)
    reference_prices: dict[str, tuple[str, str, Decimal, Decimal]] = field(default_factory=lambda: {
        "POLYESTER STAPLE FIBRE": ("USD", "KG", Decimal("0.80"), Decimal("2.80")),
    })
    price_deviation_factor: Decimal = Decimal("1.5")


@dataclass
class Subject:
    type: str  # party | vessel | port | country | goods
    value: str
    source: str  # e.g. "LC 59", "bill_of_lading.consignee"


@dataclass
class Hit:
    subject: Subject
    hit_type: str  # sanctions | vessel | country | dual_use | tbml_price
    matched_name: str | None
    list_source: str | None
    score: float
    severity: str
    details: dict[str, Any]



def _match_names(value: str, lst: SanctionList, cfg: ScreeningConfig, schemas: set[str]) -> list[Hit]:
    q = normalize_name(value)
    if len(q) < 3:
        return []
    choices = [n for n, e in lst.normalized if e.schema in schemas]
    ents = [e for n, e in lst.normalized if e.schema in schemas]
    def scorer(a: str, b: str, **kw: Any) -> float:
        # max of word-order-insensitive and whitespace-insensitive similarity ("BLACK WATER" vs "BLACKWATER")
        return max(fuzz.token_sort_ratio(a, b), fuzz.ratio(a.replace(" ", ""), b.replace(" ", "")))

    hits = []
    for name, score, idx in process.extract(q, choices, scorer=scorer, limit=5, score_cutoff=cfg.name_threshold):
        e = ents[idx]
        hits.append((name, score, e))
    return [Hit(subject=Subject("party", value, ""), hit_type="sanctions", matched_name=e.names[0],
                list_source=",".join(e.programs) or e.source, score=round(score / 100, 3),
                severity="critical" if score >= 95 else "major",
                details={"entity_id": e.id, "schema": e.schema, "matched_alias": name, "algorithm": "token_sort_ratio"})
            for name, score, e in hits]


def screen(subjects: list[Subject], lst: SanctionList, cfg: ScreeningConfig | None = None,
           invoice_lines: list[tuple[str, Decimal | None, str | None, str | None]] | None = None) -> list[Hit]:
    """``invoice_lines``: (description, unit_price, currency, unit) for TBML price checks."""
    cfg = cfg or ScreeningConfig()
    out: list[Hit] = []
    for s in subjects:
        if s.type == "party":
            for h in _match_names(s.value, lst, cfg, {"Person", "Company", "Organization", "LegalEntity"}):
                h.subject = s
                out.append(h)
        elif s.type == "vessel":
            imo = re.search(r"\bIMO\s*:?\s*(\d{7})\b", s.value.upper())
            if imo and imo.group(1) in lst.by_imo:
                e = lst.by_imo[imo.group(1)]
                out.append(Hit(s, "vessel", e.names[0], ",".join(e.programs), 1.0, "critical",
                               {"entity_id": e.id, "imo": imo.group(1)}))
            else:
                for h in _match_names(re.sub(r"\bVOY.*$", "", s.value, flags=re.I), lst, cfg, {"Vessel"}):
                    h.subject, h.hit_type = s, "vessel"
                    out.append(h)
        elif s.type in ("port", "country"):
            text = normalize_text(s.value)
            for c in cfg.high_risk_countries:
                if re.search(rf"\b{re.escape(c)}\b", text):
                    out.append(Hit(s, "country", c, "high-risk jurisdiction list", 1.0, "major",
                                   {"jurisdiction": c}))
        elif s.type == "goods":
            text = normalize_text(s.value)
            for kw in cfg.dual_use_keywords:
                if re.search(rf"\b{re.escape(kw)}\b", text):
                    out.append(Hit(s, "dual_use", kw, "dual-use keyword list (SCOMET / EU 2021/821)", 0.7, "major",
                                   {"keyword": kw, "note": "keyword match only; check HS code and licence"}))
    for desc, price, cur, _unit in invoice_lines or []:
        if price is None:
            continue
        d = normalize_text(desc)
        for key, (rcur, runit, low, high) in cfg.reference_prices.items():
            if key in d and (cur in (None, rcur)):
                if price > high * cfg.price_deviation_factor or price < low / cfg.price_deviation_factor:
                    out.append(Hit(Subject("goods", desc, "commercial_invoice.line_items"), "tbml_price", key,
                                   "reference price table", 0.8, "major",
                                   {"unit_price": str(price), "expected_range": [str(low), str(high)],
                                    "unit": runit, "currency": rcur}))
    return out
