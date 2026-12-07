"""Document-verification rulebook (pack-level checks for the /dashboard). See docs/rulebook.md."""
from te_rules.verification.framework import (
    RULEBOOK,
    RULEBOOK_VERSION,
    DocVerdict,
    Outcome,
    PackContext,
    Sev,
    VDoc,
    VResult,
    run_pack,
    verdict,
)
from te_rules.verification.manual import ManualCheck, manual_checks_for


def rulebook() -> list[dict[str, object]]:
    import te_rules.verification.rules  # noqa: F401

    return [{"id": r.meta.id, "title": r.meta.title, "category": r.meta.category, "severity": r.meta.severity.value,
             "applies_to": [t.value for t in r.meta.applies_to] if r.meta.applies_to else ["all"],
             "description": r.meta.description, "refs": list(r.meta.refs)}
            for r in sorted(RULEBOOK.values(), key=lambda r: r.meta.id)]


__all__ = ["RULEBOOK", "RULEBOOK_VERSION", "DocVerdict", "ManualCheck", "Outcome", "PackContext", "Sev", "VDoc",
           "VResult", "manual_checks_for", "rulebook", "run_pack", "verdict"]
