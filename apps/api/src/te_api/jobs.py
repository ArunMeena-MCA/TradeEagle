"""Helpers for handing work to the Celery worker (prod) or an in-process task (dev/tests)."""
from __future__ import annotations

import dataclasses
import uuid

from te_core.tenancy import Principal


def principal_payload(p: Principal) -> dict[str, object]:
    d = dataclasses.asdict(p)
    d["roles"] = sorted(p.roles)
    return {k: (str(v) if isinstance(v, uuid.UUID) else v) for k, v in d.items()}
