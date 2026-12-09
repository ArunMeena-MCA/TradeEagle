"""Reading the credit for UCP 600 / ISBP 745 checks: documents required (46A), originals and copies, quantities and
tolerances, partial shipments, presentation date and banking days. Pure helpers, no rules here."""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
from itertools import pairwise

from te_domain.documents import DocType
from te_domain.normalize import normalize_text

from te_rules.verification.framework import PackContext, VDoc, raw, val
from te_rules.verification.rules.common import SHIPMENT, lc_text

# ---------------------------------------------------------------- the credit's "documents required" (46A)
# For each item the earliest match wins: "draft ... for 100 percent of invoice value" is a draft, not an invoice.
_DOC_PATTERNS: list[tuple[DocType, str]] = [
    (DocType.COMMERCIAL_INVOICE, r"COMMERCIAL INVOICES?|\bINVOICES?\b"),
    (DocType.BILL_OF_LADING, r"BILLS? OF LADING|\bB/LS?\b|(?:MULTIMODAL|COMBINED) TRANSPORT DOCUMENTS?"),
    (DocType.AIR_WAYBILL, r"AIR ?WAY ?BILLS?|AIR CONSIGNMENT NOTE|\bAWB\b"),
    (DocType.INSURANCE_DOCUMENT, r"INSURANCE"),
    (DocType.CERTIFICATE_OF_ORIGIN, r"CERTIFICATES? OF ORIGIN|ORIGIN CERTIFICATE"),
    (DocType.PACKING_LIST, r"PACKING (?:AND WEIGHTS? )?(?:LIST|NOTE|SLIP)"),
    (DocType.WEIGHT_LIST, r"WEIGHT (?:LIST|NOTE|CERTIFICATE)|CERTIFICATES? OF WEIGHT"),
    (DocType.INSPECTION_CERTIFICATE, r"INSPECTION|CERTIFICATE OF (?:QUALITY|ANALYSIS)|QUALITY CERTIFICATE|"
                                     r"SURVEY REPORT|MILL TEST|TEST CERTIFICATE|TEST REPORT|CERTIFICATE OF CONFORMITY|"
                                     r"FUMIGATION|PHYTOSANITARY|(?:HEALTH|SANITARY|VETERINARY|HALAL|RADIATION) "
                                     r"CERTIFICATE"),
    (DocType.BENEFICIARY_CERTIFICATE, r"BENEFICIARY'?S? (?:CERTIFICATE|DECLARATION|STATEMENT)|"
                                      r"WARRANTY CERTIFICATE|CERTIFICATE OF WARRANTY"),
    (DocType.DRAFT_BILL_OF_EXCHANGE, r"\bDRAFTS?\b|\bDRAFT\(S\)|BILLS? OF EXCHANGE"),
]
_NUM = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5, "SIX": 6, "DUPLICATE": 2, "TRIPLICATE": 3,
        "QUADRUPLICATE": 4}
_W = r"(\d+|ONE|TWO|THREE|FOUR|FIVE|SIX)"


def _n(tok: str | None) -> int | None:
    if not tok:
        return None
    return int(tok) if tok.isdigit() else _NUM.get(tok.upper())


@dataclass
class RequiredDoc:
    """One item of the documents required by the credit, e.g. '1. Signed commercial invoice in 3 originals...'."""

    no: int
    text: str  # upper case, whitespace collapsed
    doc_type: DocType | None
    originals: int | None = None  # how many originals the credit asks for (None = not stated)
    copies: int | None = None
    full_set: bool = False
    copies_only: bool = False  # only copies asked for: originals or copies are acceptable (UCP 600 17(d))
    signed: bool = False  # the credit expressly asks for a signed document

    source: str = ""  # where it comes from when not a numbered 46A item, e.g. "field 42C"

    @property
    def label(self) -> str:
        short = self.text[:80].capitalize() + ("..." if len(self.text) > 80 else "")  # the text is upper case
        return f"{self.source or f'item {self.no}'} ({short})"

    @property
    def counts(self) -> str:
        if self.full_set:
            return f"full set ({self.originals or 'all'} originals)"
        parts = []
        if self.originals:
            parts.append(f"{self.originals} original(s)")
        if self.copies:
            parts.append(f"{self.copies} cop{'y' if self.copies == 1 else 'ies'}")
        if not parts:
            return "copies acceptable" if self.copies_only else "at least 1 original (UCP 600 17(a))"
        return " + ".join(parts)


def _items_text(ctx: PackContext) -> str:
    lc = ctx.lc
    if lc is not None and lc.documents_required.raw:
        return lc.documents_required.raw
    d = ctx.lc_doc
    t = (d.text if d else "") or ""
    m = re.search(r"(?:DOCUMENTS REQUIRED|46A)[:\s]*(.*?)(?:ADDITIONAL CONDITIONS|47A|PERIOD FOR PRESENTATION|71B|$)",
                  t, re.I | re.S)
    return m.group(1) if m else ""


def _split_items(body: str) -> list[tuple[int, str]]:
    """Numbered items ('1. ...', '2) ...') or SWIFT-style '+' bullets, in order."""
    parts = re.split(r"(?:^|\n)\s*(\d{1,2})\s*[.)]\s+", "\n" + body)
    if len(parts) > 1:
        return [(int(parts[i]), parts[i + 1]) for i in range(1, len(parts) - 1, 2)]
    if not body.lstrip().startswith("+"):
        return []
    bullets = [b for b in re.split(r"(?:^|\n)\s*\+\s*", "\n" + body) if b.strip()]
    return list(enumerate(bullets, start=1))


def required_docs(ctx: PackContext) -> list[RequiredDoc] | None:
    """The documents the credit stipulates: one per numbered or '+' item of 46A, plus a draft when 42C asks for
    one. None = no list could be read."""
    out: list[RequiredDoc] = []
    for no, item in _split_items(_items_text(ctx)):
        text = re.sub(r"\s+", " ", item).strip().upper()
        if not text:
            continue
        hits = sorted((m.start(), m.end(), t) for t, rx in _DOC_PATTERNS if (m := re.search(rx, text)))
        r = RequiredDoc(no=no, text=text, doc_type=hits[0][2] if hits else None)
        if m := re.search(rf"\b{_W}\s*/\s*{_W}\s+ORIGINALS?", text):
            r.originals, r.full_set = _n(m.group(2)), True
        elif m := re.search(rf"\b{_W}\s+ORIGINALS?", text):
            r.originals = _n(m.group(1))
        if m := re.search(rf"\b{_W}\s+(?:NON[- ]NEGOTIABLE\s+)?(?:COPIES|COPY)\b", text):
            r.copies = _n(m.group(1))
        if m := re.search(r"\bIN (DUPLICATE|TRIPLICATE|QUADRUPLICATE)\b", text):  # 17(e)(ii): 1 original + copies
            r.originals, r.copies = 1, (_n(m.group(1)) or 2) - 1
        r.full_set = r.full_set or "FULL SET" in text
        r.copies_only = (r.originals is None and not r.full_set and "ORIGINAL" not in text
                         and bool(re.search(r"\bCOPY\b|\bCOPIES\b|PHOTOCOPY", text)))
        r.signed = bool(re.search(r"\bSIGNED\b", text))
        out.append(r)
        # 'CERTIFICATE OF QUALITY AND CERTIFICATE OF WEIGHT ...': one item asking for two documents
        for (_, end, _), (start, _, t2) in pairwise(hits):
            if t2 != r.doc_type and re.fullmatch(r"\s*(?:AND|&)\s*", text[end:start]):
                out.append(replace(r, doc_type=t2))
    drafts_at = raw(ctx.lc_doc, "drafts_at")  # MT700 42C: drafts are required even if 46A does not list them
    if drafts_at and out and not any(r.doc_type == DocType.DRAFT_BILL_OF_EXCHANGE for r in out):
        text = f"DRAFT AT {drafts_at} DRAWN ON {raw(ctx.lc_doc, 'drawee') or 'THE DRAWEE'}".upper()
        out.append(RequiredDoc(no=len(out) + 1, text=text, doc_type=DocType.DRAFT_BILL_OF_EXCHANGE, originals=1,
                               signed=True, source="field 42C"))
    return out or None


# What a certificate is about: tells apart several items of one document type (e.g. an inspection certificate and a
# fumigation certificate, both read as inspection certificates).
_SUBJECTS = ("FUMIGATION", "PHYTOSANITARY", "VETERINARY", "HEALTH", "SANITARY", "HALAL", "RADIATION", "MILL TEST",
             "ANALYSIS", "WEIGHT", "QUALITY", "QUANTITY", "SURVEY", "INSPECTION")


def subject(text: str | None) -> str | None:
    """The first subject word of a credit item or document title ('WEIGHT AND QUALITY INSPECTION ...' -> 'WEIGHT')."""
    up = (text or "").upper()
    hits = [(m.start(), s) for s in _SUBJECTS if (m := re.search(rf"\b{s}\b", up))]
    return min(hits)[1] if hits else None


def doc_head(d: VDoc) -> str:
    """Title and top of a document: where it says what it is."""
    return ((raw(d, "title") or "") + "\n" + "\n".join((d.text or "").splitlines()[:12])).upper()


def matches_item(item: RequiredDoc, d: VDoc) -> bool:
    s = subject(item.text)
    return s is not None and re.search(rf"\b{s}\b", doc_head(d)) is not None


# Words that tell certificates apart beyond their first subject ('RADIOACTIVE' in an item, 'RADIATION' in a title).
_TOPICS = ("FUMIGAT", "PHYTOSANITAR", "VETERINAR", "HEALTH", "SANITAR", "HALAL", "RADI(?:ATION|OACTIV)", "EXPLOSIV",
           "HAZARD", "MILL TEST", "ANALYS", "WEIGHT", "QUALITY", "QUANTITY", "SURVEY", "PRE-SHIPMENT", "PRESHIPMENT",
           "FACTORY ACCEPTANCE", "WARRANT", "CONFORMITY")


def _best_item(items: list[RequiredDoc], d: VDoc) -> RequiredDoc:
    """Of several items of one document type, the one whose subject the document's title shows; failing that, the one
    sharing most topic words with the top of the document."""
    head = doc_head(d)
    exact = [r for r in items if matches_item(r, d)]
    pool = exact or items
    def score(r: RequiredDoc) -> int:
        return sum(1 for t in _TOPICS if re.search(rf"\b{t}", r.text) and re.search(rf"\b{t}", head))
    best = max(pool, key=score)
    return best if score(best) > 0 or not exact else exact[0]


def required_for(ctx: PackContext, doc_type: DocType, d: VDoc | None = None) -> RequiredDoc | None:
    """The credit's item for this document type. When the credit lists several items of the type (an inspection and a
    fumigation certificate), the one whose subject the document's title shows."""
    items = [r for r in required_docs(ctx) or [] if r.doc_type == doc_type]
    if len(items) > 1 and d is not None:
        return _best_item(items, d)
    return items[0] if items else None


def presented_for(ctx: PackContext, item: RequiredDoc) -> list[VDoc]:
    """Documents of the pack that answer this item."""
    docs = ctx.of(item.doc_type) if item.doc_type else []
    siblings = [r for r in required_docs(ctx) or [] if r.doc_type == item.doc_type]
    if len(siblings) > 1:
        return [x for x in docs if _best_item(siblings, x) == item]
    return docs


_COPY = re.compile(r"\bNON[- ]?NEGOTIABLE\s+COPY\b|\bCOPY\s*[-(]?\s*NOT\s+NEGOTIABLE\b|\bPHOTO\s?COPY\b|"
                   r"^\s*(?:DUPLICATE\s+)?COPY\s*$", re.I | re.M)
_ORIGINAL = re.compile(r"^\s*(?:FIRST |SECOND |THIRD |1ST |2ND |3RD )?ORIGINAL\s*$", re.I | re.M)


def looks_copy(d: VDoc) -> bool:
    """The document marks itself as a copy (and not also as an original)."""
    t = d.text or ""
    return bool(_COPY.search(t)) and not _ORIGINAL.search(t)


# ---------------------------------------------------------------- dates: banking days (weekends only)
def is_banking_day(d: date) -> bool:
    """Saturday and Sunday are treated as closed; public holidays at the place of presentation are not known."""
    return d.weekday() < 5


def next_banking_day(d: date) -> date:
    while not is_banking_day(d):
        d += timedelta(days=1)
    return d


def add_banking_days(d: date, n: int) -> date:
    while n > 0:
        d += timedelta(days=1)
        if is_banking_day(d):
            n -= 1
    return d


def presentation_date(ctx: PackContext) -> tuple[date | None, str]:
    """(date, how it was determined): the receipt date outside training mode, else the draft / latest document."""
    if ctx.presented_on is not None and not ctx.training_mode:
        return ctx.presented_on, "date the documents were received"
    draft = ctx.first(DocType.DRAFT_BILL_OF_EXCHANGE)
    if draft is not None and val(draft, "issue_date"):
        return val(draft, "issue_date"), "date of the draft"
    dates = [val(x, "issue_date") for x in ctx.of(*SHIPMENT) if val(x, "issue_date")]
    if dates:
        return max(dates), "latest document date (earliest possible presentation)"
    return None, ""


# ---------------------------------------------------------------- quantities and tolerances (UCP 600 Art. 30)
COUNT_UNITS = {"PIECES", "PIECE", "PCS", "PC", "UNITS", "UNIT", "SETS", "SET", "NOS", "PAIRS", "CARTONS", "CRATES",
               "BAGS", "DRUMS", "BALES", "BOXES", "PACKAGES", "ITEMS", "ROLLS", "BOTTLES", "CONTAINERS"}
_QTY = re.compile(r"\b(ABOUT|APPROXIMATELY|APPROX\.?|CIRCA)?\s*(\d[\d,]*(?:\.\d+)?)\s*(PIECES?|PCS|PC|UNITS?|"
                  r"SETS?|NOS|PAIRS|CARTONS|CRATES|BAGS|DRUMS|BALES|BOXES|PACKAGES|ITEMS|ROLLS|BOTTLES|METRIC TONS?|"
                  r"MTS?|TONS?|TONNES?|KGS?|KILOGRAMS?|LBS|METRES|METERS|LITRES|LITERS|CBM)\b")
_ABOUT = r"\b(?:ABOUT|APPROXIMATELY|APPROX\.?|CIRCA)\b"


@dataclass
class CreditQuantity:
    qty: Decimal
    unit: str
    about: bool  # "about" / "approximately": +/-10 % (Art. 30(a))
    raw: str

    @property
    def counted(self) -> bool:  # stated in packing units or individual items: no 5 % tolerance (Art. 30(b))
        return self.unit in COUNT_UNITS


def _goods_text(ctx: PackContext) -> str:
    """Extracted 45A goods description, then the description section of the LC text (quantities often follow)."""
    lc = ctx.lc_doc
    text = (raw(lc, "goods_description") or "").upper()
    if lc is not None:
        m = re.search(r"DESCRIPTION OF GOODS(.*?)(?:DOCUMENTS REQUIRED|46A|$)", lc.text or "", re.I | re.S)
        text += "\n" + (m.group(1) if m else "").upper()
    return text


def credit_quantity(ctx: PackContext) -> CreditQuantity | None:
    m = _QTY.search(_goods_text(ctx))
    if not m:
        return None
    return CreditQuantity(Decimal(m.group(2).replace(",", "")), m.group(3), bool(m.group(1)), m.group(0).strip())


def quantity_tolerance(ctx: PackContext, q: CreditQuantity) -> tuple[Decimal, str]:
    """(percent, why) for the quantity: stated in the credit, 'about' 10 %, bulk 5 %, counted units 0."""
    m = re.search(r"(\d{1,2})\s*%\s*(?:MORE OR LESS|\+/-)|(?:\+/-|PLUS/MINUS|PLUS OR MINUS)\s*(\d{1,2})\s*%",
                  _goods_text(ctx))
    if m:
        return Decimal(m.group(1) or m.group(2)), "tolerance stated in the credit"
    if q.about:
        return Decimal(10), "'about' allows 10 % (UCP 600 30(a))"
    if q.counted:
        return Decimal(0), f"quantity stated in {q.unit.lower()}: no tolerance (UCP 600 30(b))"
    return Decimal(5), "bulk quantity: 5 % (UCP 600 30(b))"


def amount_about(ctx: PackContext) -> bool:
    """The credit amount is qualified 'about' / 'approximately' (UCP 600 30(a): +/-10 %)."""
    lc = ctx.lc
    if lc is None:
        return False
    if re.search(_ABOUT, (lc.amount.raw or "").upper()):
        return True
    if lc.amount.value is None:
        return False
    figure = f"{lc.amount.value:,.2f}".replace(",", ",?").replace(".", r"\.")
    return bool(re.search(_ABOUT + r"\s*(?:[A-Z]{3}\s*)?" + figure, lc_text(ctx).upper()))


_UNIT_ALIASES = {"METRIC TON": "MT", "TONNE": "MT", "TON": "MT", "PIECE": "PC", "PCS": "PC", "NOS": "PC",
                 "KILOGRAM": "KG", "KGS": "KG", "MTS": "MT"}


def unit_key(unit: str | None) -> str:
    """'Units' -> 'UNIT', 'METRIC TONS' -> 'MT': compares units written in different ways."""
    u = re.sub(r"[^A-Z ]", "", (unit or "").upper()).strip()
    u = _UNIT_ALIASES.get(u, u)
    if len(u) > 3 and u.endswith("S"):
        u = u[:-1]
    return _UNIT_ALIASES.get(u, u)


def invoice_quantity(d: VDoc | None, unit: str | None = None) -> Decimal | None:
    """The invoiced quantity. Given the credit's unit, only lines in that unit count: spares invoiced in sets or a
    service line in lots are not more 'units' of the goods."""
    if d is None:
        return None
    items = [li for li in getattr(d.model, "line_items", []) if li.quantity.value is not None]
    q = val(d, "total_quantity")
    q_unit = raw(d, "quantity_unit")
    if q is not None and unit and q_unit and unit_key(q_unit) == unit_key(unit):
        return Decimal(q)
    same = [li.quantity.value for li in items if unit and unit_key(li.unit.value) == unit_key(unit)]
    if same and len(same) < len(items):  # lines in mixed units: a total across them means nothing
        return sum(same, Decimal(0))
    if q is not None and not (unit and q_unit and unit_key(q_unit) != unit_key(unit)):
        return Decimal(q)
    lines = [li.quantity.value for li in items]
    return sum(lines, Decimal(0)) if lines else None


def partial_shipments_prohibited(ctx: PackContext) -> bool:
    lc = ctx.lc
    t = ((lc.partial_shipments.raw if lc else None) or "").upper()
    if not t:
        m = re.search(r"PARTIAL SHIPMENTS?[:\s]*([A-Z ]{3,20})", lc_text(ctx).upper())
        t = m.group(1) if m else ""
    return bool(re.search(r"NOT ALLOWED|PROHIBITED|NOT PERMITTED|NOT ACCEPTABLE", t))


# ---------------------------------------------------------------- countries (origin checks)
_DEMONYMS = {"INDIAN": "INDIA", "EMIRATI": "UNITED ARAB EMIRATES", "UAE": "UNITED ARAB EMIRATES", "CHINESE": "CHINA",
             "PRC": "CHINA", "USA": "UNITED STATES", "US": "UNITED STATES", "AMERICAN": "UNITED STATES",
             "UK": "UNITED KINGDOM", "BRITISH": "UNITED KINGDOM", "GERMAN": "GERMANY", "TURKISH": "TURKEY",
             "VIETNAMESE": "VIETNAM", "THAI": "THAILAND", "PAKISTANI": "PAKISTAN", "BANGLADESHI": "BANGLADESH"}


def country(text: str | None) -> str:
    t = re.sub(r"\b(ORIGIN|OF|COUNTRY|MADE IN|GOODS|THE)\b", " ", normalize_text(text))
    t = re.sub(r"\s+", " ", t).strip()
    return _DEMONYMS.get(t, t)


def same_country(a: str | None, b: str | None) -> bool:
    ca, cb = country(a), country(b)
    return not ca or not cb or ca == cb or ca in cb or cb in ca


# Countries a port or place commonly ends with ('SOHAR PORT, OMAN'): enough to tell 'any port in the UAE' apart.
_COUNTRIES = {"UNITED ARAB EMIRATES", "INDIA", "CHINA", "OMAN", "SAUDI ARABIA", "QATAR", "KUWAIT", "BAHRAIN", "IRAN",
              "IRAQ", "PAKISTAN", "BANGLADESH", "SRI LANKA", "SINGAPORE", "MALAYSIA", "INDONESIA", "THAILAND",
              "VIETNAM", "JAPAN", "SOUTH KOREA", "KOREA", "TAIWAN", "HONG KONG", "TURKEY", "EGYPT", "JORDAN",
              "UNITED STATES", "UNITED KINGDOM", "GERMANY", "NETHERLANDS", "BELGIUM", "FRANCE", "ITALY", "SPAIN",
              "RUSSIA", "SOUTH AFRICA", "KENYA", "TANZANIA", "NIGERIA", "BRAZIL", "AUSTRALIA", "YEMEN", "DJIBOUTI"}


def other_country(place: str | None, land: str | None) -> bool:
    """The place ends with a country name, and it is not 'land' ('SOHAR PORT, OMAN' vs 'THE UAE'). Unknown or
    unnamed countries are not a conflict."""
    if not place or not land:
        return False
    tail = country(place.split(",")[-1]) if "," in place else ""
    return tail in _COUNTRIES and not same_country(tail, land)


def origin_in_text(text: str | None) -> str | None:
    """'Country of origin: India.' -> 'INDIA' (first occurrence)."""
    m = re.search(r"COUNTRY OF ORIGIN\s*[:\-]?\s*\n?\s*([A-Z][A-Z ]{1,30}?)(?:[.,;\n(]|$)", (text or "").upper())
    return m.group(1).strip() if m else None


def credit_origin(ctx: PackContext) -> str | None:
    lc = ctx.lc_doc
    if lc is None:
        return None
    return raw(lc, "country_of_origin") or origin_in_text(lc_text(ctx))
