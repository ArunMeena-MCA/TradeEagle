"""List the Gemini models your GEMINI_API_KEY can use, then smoke-test GEMINI_MODEL with one tiny JSON call.

    uv run python scripts/list_gemini_models.py
"""
from __future__ import annotations

import asyncio

from google import genai
from te_ai.llm.base import LLMRequest
from te_ai.llm.gemini_provider import GeminiProvider
from te_core.config import get_settings


async def main() -> None:
    s = get_settings()
    if s.gemini_api_key is None:
        raise SystemExit("GEMINI_API_KEY is not set in .env")
    key = s.gemini_api_key.get_secret_value()
    client = genai.Client(api_key=key)
    names = [m.name.removeprefix("models/") for m in client.models.list()
             if "generateContent" in (m.supported_actions or [])]
    print("Models available to this key:")
    for n in sorted(names):
        print(("  * " if n == s.gemini_model else "    ") + n)
    if s.gemini_model not in names:
        print(f"\nGEMINI_MODEL={s.gemini_model} is NOT in the list - copy the right id into .env")
        return
    schema = {"type": "object", "additionalProperties": False, "required": ["ok"],
              "properties": {"ok": {"type": "boolean"}}}
    resp = await GeminiProvider(key).complete(LLMRequest(model=s.gemini_model, system="Answer in JSON.",
                                                         user='Return {"ok": true}.', json_schema=schema))
    print(f"\nSmoke test with {s.gemini_model}: {resp.text.strip()}  "
          f"(in={resp.input_tokens}, out={resp.output_tokens} tokens)")


if __name__ == "__main__":
    asyncio.run(main())
