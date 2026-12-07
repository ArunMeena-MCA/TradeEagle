"""JSON structured logging with tenant / user correlation. Never log document content or PII."""
from __future__ import annotations

import json
import logging
import sys
from datetime import UTC, datetime

from te_core.tenancy import current_principal


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        p = current_principal()
        payload: dict[str, object] = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
            "tenant_id": str(p.tenant_id) if p else None,
            "user_id": str(p.user_id) if p and p.user_id else None,
        }
        extra = getattr(record, "extra_fields", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)
    # third-party chatter (per-request HTTP lines, SDK feature notices); their warnings and errors still show
    for noisy in ("httpx", "httpx2", "httpcore", "sqlalchemy.engine", "google_genai", "google_genai.models",
                  "anthropic"):
        logging.getLogger(noisy).setLevel("WARNING")


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)
