"""Deterministic offline provider: lets the whole pipeline run with no API key (dev, CI, demos)."""
from __future__ import annotations

import json
import re

from te_ai.heuristics import classify_text, heuristic_extract
from te_ai.llm.base import LLMRequest, LLMResponse, ProviderError


class MockProvider:
    name = "mock"

    async def complete(self, req: LLMRequest) -> LLMResponse:
        prompt_id = req.metadata.get("prompt_id")
        v = req.metadata.get("variables", {})
        if prompt_id == "classify.page":
            doc_type, conf, cont = classify_text(v["page_text"])
            title = next((m.group(1) for m in re.finditer(r"^\[(p\d+-l\d+)\]", v["page_text"], re.M)), None)
            out = {"doc_type": doc_type, "confidence": conf, "is_continuation": cont, "title_line_key": title,
                   "reason": "heuristic (mock provider)"}
        elif prompt_id == "extract.document":
            props = (req.json_schema or {}).get("properties", {})
            names = list(props.get("fields", {}).get("properties", {}))
            out = heuristic_extract(v["document_text"], names, "line_items" in props)
        else:
            raise ProviderError(f"mock provider has no handler for {prompt_id}")
        text = json.dumps(out)
        return LLMResponse(text=text, model="mock", provider=self.name, input_tokens=len(req.user) // 4,
                           output_tokens=len(text) // 4, stop_reason="end_turn")
