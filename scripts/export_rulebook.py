"""Generate docs/rulebook.md from the rule registry (single source of truth: the code).

    uv run python scripts/export_rulebook.py
"""
from __future__ import annotations

from collections import defaultdict
from pathlib import Path

from te_domain.documents import DOC_TYPE_LABELS, DocType
from te_domain.swift_mt700 import mapping_rows
from te_rules.verification import RULEBOOK_VERSION, manual_checks_for, rulebook

OUT = Path(__file__).resolve().parents[1] / "docs" / "rulebook.md"
MT700_OUT = OUT.with_name("mt700-mapping.md")

MT700_INTRO = """# SWIFT MT700 tag mapping

Generated from `te_domain.swift_mt700.MT700_TAGS` by `scripts/export_rulebook.py`; do not edit by hand.

An issued credit uploaded as a `.txt` SWIFT MT700 (FIN block `{4: ... -}` or a printed copy with
`:20:` / `20: Documentary Credit Number:` lines) is read by a **deterministic parser**, not the LLM. Each tag
fills the fields of the *Documentary credit (MT700)* document below; every value keeps the text line it came
from, so the viewer highlights it. The MT700 is the **source of truth** for the pack: every cross-document
rule compares the other documents with these values. With no MT700 the LC application is used instead.

- Letter options (`41a`, `42a`, `51a`, `53a`, `57a`, `58a`) accept any option letter (A = BIC, D = name and
  address). A BIC is kept but never compared as a bank name.
- MT701 continuations `45B` / `46B` / `47B` are appended to `45A` / `46A` / `47A`.
- Formats: dates `YYMMDD`; `32B` currency + amount with a comma decimal (`USD28000,00`); `39A` `nn/nn`.
- Header: block 1 sender (logical terminal → BIC) = issuing bank; block 2 receiver = advising bank.
- Rule VR-018 checks the message: mandatory tags present, formats readable, `44C` xor `44D`, `42C` with `42a`
  (or `42M` / `42P` alone), `41a` BY value, `40A` irrevocable, `40E` UCP. VR-021 compares the LC application
  with the MT700 (credit issued as applied for).
- Amendments (MT707) are not applied automatically: a manual check asks the examiner to apply them.

| Tag | Field name | M/O | Model fields | Used for validation |
|---|---|---|---|---|
"""


def write_mt700_mapping() -> None:
    rows = [f"| {r['tag']} | {r['name']} | {r['status'][0]} | `{r['fields'].replace(', ', '`, `')}` | "
            f"{r['used_for']} |" if r["fields"] else
            f"| {r['tag']} | {r['name']} | {r['status'][0]} | - | {r['used_for']} |" for r in mapping_rows()]
    MT700_OUT.write_text(MT700_INTRO + "\n".join(rows) + "\n", encoding="utf-8")
    print(f"wrote {MT700_OUT} ({len(rows)} tags)")


def main() -> None:
    rules = rulebook()
    by_cat: dict[str, list[dict[str, object]]] = defaultdict(list)
    for r in rules:
        by_cat[str(r["category"])].append(r)
    lines = [
        "# Document verification rulebook",
        "",
        f"Version `{RULEBOOK_VERSION}` - {len(rules)} rules. Generated from the code by "
        "`scripts/export_rulebook.py`; do not edit by hand.",
        "",
        "Every rule runs on each uploaded document and reports **pass**, **fail**, **warning**, **check manually** "
        "or **not applicable**, with the evidence (document, field, page, highlighted box). Cross-document rules "
        "compare a document with the other documents in the same *pack*. The credit terms come from the issued credit "
        "(**SWIFT MT700** `.txt`, see [mt700-mapping.md](mt700-mapping.md)); the **LC application** is the reference "
        "only when no MT700 is in the pack.",
        "",
        "**Verdict:** a document is **Suspicious** if any *critical* or *major* rule fails or warns; otherwise it is "
        "**Verified**. *Check manually* items never change the verdict but must be completed by the reviewer. "
        "Training mode (`VERIFICATION_TRAINING_MODE=true`) downgrades SPECIMEN/SAMPLE marks and future dates to "
        "info, for sample packs only.",
        "",
        "ISBP 821 paragraph references are indicative and must be confirmed against the licensed ICC text.",
        "",
    ]
    for cat, rs in by_cat.items():
        lines += [f"## {cat}", "", "| ID | Rule | Severity | Applies to | What it checks | Reference |",
                  "|---|---|---|---|---|---|"]
        for r in rs:
            applies = ", ".join(DOC_TYPE_LABELS.get(DocType(t), t) if t != "all" else "All documents"
                                for t in r["applies_to"])  # type: ignore[union-attr]
            refs = ", ".join(r["refs"]) or "-"  # type: ignore[arg-type]
            lines.append(f"| {r['id']} | {r['title']} | {r['severity']} | {applies} | {r['description']} | {refs} |")
        lines.append("")
    lines += ["## Manual checks by document type", "",
              "Shown on every document's detail page under *Check manually*.", ""]
    for t in DocType:
        if t == DocType.OTHER:
            continue
        lines.append(f"### {DOC_TYPE_LABELS[t]}")
        for m in manual_checks_for(t):
            src = f" *Source: {m.external_source}.*" if m.external_source else ""
            lines.append(f"- **{m.title}** - {m.how}{src}")
        lines.append("")
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT} ({len(rules)} rules)")
    write_mt700_mapping()


if __name__ == "__main__":
    main()
