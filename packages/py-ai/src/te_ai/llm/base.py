"""Provider-agnostic LLM request/response types and the provider protocol.

Business code never imports a vendor SDK; it calls ``LLMGateway.run(route, prompt_id, ...)`` and providers are
plugged in behind this protocol (Anthropic native, LiteLLM for anything else, Mock for offline dev/tests).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class Attachment:
    mime: str  # image/png, image/jpeg, application/pdf
    data: bytes


@dataclass
class LLMRequest:
    model: str
    system: str
    user: str
    json_schema: dict[str, Any] | None = None
    max_tokens: int = 4096
    effort: str | None = None  # low | medium | high (providers that don't support it ignore it)
    attachments: list[Attachment] = field(default_factory=list)
    cache_system: bool = True
    metadata: dict[str, Any] = field(default_factory=dict)  # prompt_id, variables (used by MockProvider)


@dataclass
class LLMResponse:
    text: str
    model: str
    provider: str
    input_tokens: int = 0
    output_tokens: int = 0
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    stop_reason: str | None = None
    served_by_fallback: bool = False


class ProviderError(Exception):
    """Transient or provider-side failure: the gateway tries the next fallback."""


class ProviderRefusal(ProviderError):
    def __init__(self, message: str, category: str | None = None) -> None:
        super().__init__(message)
        self.category = category


class SchemaRejected(ProviderError):
    """Provider rejected our JSON schema for constrained decoding; retry without constrained output."""


class LLMProvider(Protocol):
    name: str

    async def complete(self, req: LLMRequest) -> LLMResponse: ...
