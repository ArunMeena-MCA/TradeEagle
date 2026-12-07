"""Per-model token prices (USD per million tokens) used for cost accounting and budgets.

Keep in sync with provider price lists; override per deployment with ``LLM_PRICES_JSON`` if needed.
Values: (input, output, cache_read). Cache writes are charged at 1.25x input (5-minute TTL).
"""
from __future__ import annotations

import json
import os

PRICES: dict[str, tuple[float, float, float]] = {
    "claude-opus-5-5": (4.00, 20.00, 0.20),
    "claude-sonnet-5-5": (2.00, 10.00, 0.10),
    "claude-haiku-5-5": (0.10, 0.50, 0.01),
    # Gemini on a free trial costs nothing; set real prices via LLM_PRICES_JSON when billing starts
    "gemini-3.6-flash": (0.0, 0.0, 0.0),
    "mock": (0.0, 0.0, 0.0),
}
if extra := os.environ.get("LLM_PRICES_JSON"):
    PRICES.update({k: tuple(v) for k, v in json.loads(extra).items()})  # type: ignore[misc]


def cost_usd(model: str, input_tokens: int, output_tokens: int, cache_read: int = 0, cache_write: int = 0) -> float:
    key = model.split("/")[-1]
    inp, out, cr = PRICES.get(key, (0.0, 0.0, 0.0))
    return round((input_tokens * inp + output_tokens * out + cache_read * cr + cache_write * inp * 1.25) / 1e6, 6)
