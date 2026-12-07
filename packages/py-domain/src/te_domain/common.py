"""Shared value objects: bounding boxes, source spans, evidenced values, parties."""
from __future__ import annotations

from decimal import Decimal
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

BBox = tuple[float, float, float, float]  # x0, y0, x1, y1 normalised 0-1, origin top-left


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class SourceSpan(Model):
    """Where a value came from in a SWIFT message (field tag + char offsets inside that field)."""

    field: str
    start: int
    end: int
    text: str


class Evidenced(Model, Generic[T]):
    """A value plus the evidence that supports it.

    ``raw`` is the text exactly as printed; ``value`` is the normalised value computed *in code* from ``raw``.
    ``line_keys`` reference OCR lines (citation targets); ``page_no``/``bbox`` are derived from those lines
    by the grounding step, never invented by an LLM.
    """

    raw: str | None = None
    value: T | None = None
    line_keys: list[str] = Field(default_factory=list)
    page_no: int | None = None
    bbox: BBox | None = None
    confidence: float = 0.0
    grounding_score: float = 0.0
    note: str | None = None

    @property
    def present(self) -> bool:
        return self.value is not None or bool(self.raw)


class Address(Model):
    lines: list[str] = Field(default_factory=list)
    country: str | None = None  # ISO 3166-1 alpha-2 when determinable

    @property
    def text(self) -> str:
        return ", ".join(self.lines)


class Party(Model):
    name: str | None = None
    address: Address | None = None
    bic: str | None = None

    @property
    def display(self) -> str:
        parts = [self.name or ""]
        if self.address and self.address.lines:
            parts.append(self.address.text)
        return ", ".join(p for p in parts if p)


class Money(Model):
    currency: str | None = None
    amount: Decimal | None = None
