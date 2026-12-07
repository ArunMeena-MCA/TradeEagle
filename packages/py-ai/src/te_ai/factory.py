"""Builds the gateway and OCR provider from settings (single place that knows which vendors are configured)."""
from __future__ import annotations

from pathlib import Path

from te_core.config import Settings

from te_ai.llm.base import LLMProvider
from te_ai.llm.gateway import LLMGateway, Recorder
from te_ai.llm.mock_provider import MockProvider
from te_ai.ocr.base import OcrProvider
from te_ai.ocr.native import NativePdfOcr
from te_ai.prompts import PromptRegistry

ROUTES = ("classification", "extraction")


def _prompts_dir(settings: Settings) -> Path:
    p = Path(settings.prompts_dir)
    if p.is_absolute() or p.exists():
        return p
    # walk up from this file to the repo root (works for editable installs and tests)
    for parent in Path(__file__).resolve().parents:
        if (parent / "prompts").is_dir():
            return parent / "prompts"
    raise FileNotFoundError("prompts directory not found; set PROMPTS_DIR")


def build_gateway(settings: Settings, recorder: Recorder | None = None) -> LLMGateway:
    providers: dict[str, LLMProvider] = {"mock": MockProvider()}
    if settings.anthropic_api_key is not None:
        from te_ai.llm.anthropic_provider import AnthropicProvider

        providers["anthropic"] = AnthropicProvider(
            api_key=settings.anthropic_api_key.get_secret_value(), base_url=settings.anthropic_base_url,
            timeout=settings.llm_timeout_seconds, max_retries=settings.llm_max_retries)
    if settings.gemini_api_key is not None:
        from te_ai.llm.gemini_provider import GeminiProvider

        providers["gemini"] = GeminiProvider(api_key=settings.gemini_api_key.get_secret_value(),
                                             timeout=settings.llm_timeout_seconds)
    if any(spec.startswith("litellm:") for specs in settings.llm_fallbacks.values() for spec in specs) or \
            settings.llm_provider_default == "litellm":
        from te_ai.llm.litellm_provider import LiteLLMProvider

        providers["litellm"] = LiteLLMProvider(timeout=settings.llm_timeout_seconds)

    default = settings.llm_provider_default
    if default not in ("mock", "litellm") and default not in providers:
        key = {"anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}.get(default, default)
        raise RuntimeError(f"LLM_PROVIDER_DEFAULT={default} but {key} is not set in .env")

    routes: dict[str, str] = {}
    for r in ROUTES:
        if default == "mock":
            routes[r] = "mock:mock"  # offline mode
        elif default == "gemini":
            routes[r] = f"gemini:{settings.gemini_route_model(r)}"  # Claude routes stay configured, unused
        else:
            routes[r] = settings.route(r)
    return LLMGateway(providers=providers, prompts=PromptRegistry.from_dir(_prompts_dir(settings)), routes=routes,
                      fallbacks=settings.llm_fallbacks, recorder=recorder)


def build_ocr(settings: Settings) -> OcrProvider:
    scanned: OcrProvider | None = None
    if settings.ocr_provider == "azure_di" and settings.azure_di_endpoint and settings.azure_di_key:
        from te_ai.ocr.azure_di import AzureDocumentIntelligenceOcr

        scanned = AzureDocumentIntelligenceOcr(settings.azure_di_endpoint, settings.azure_di_key.get_secret_value())
    return NativePdfOcr(scanned_ocr=scanned)
