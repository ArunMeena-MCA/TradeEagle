"""Azure AI Document Intelligence (prebuilt-layout) adapter for scanned pages.

Data residency: create the resource in the tenant's region (e.g. Central India) and point ``AZURE_DI_ENDPOINT``
at it. Only the pages that need OCR are sent (``pages`` parameter).
"""
from __future__ import annotations

import asyncio
import base64
from typing import Any

import httpx
from te_domain.layout import LayoutDocument, LayoutPage, Line

from te_ai.ocr.base import line_key

API_VERSION = "2024-11-30"
PRICE_PER_PAGE_USD = 0.01  # prebuilt-layout list price; verify for your region/commitment tier


class AzureDocumentIntelligenceOcr:
    name = "azure_di"

    def __init__(self, endpoint: str, key: str, timeout: float = 120.0) -> None:
        self.endpoint = endpoint.rstrip("/")
        self.key = key
        self.timeout = timeout

    async def analyze(self, pdf_bytes: bytes, pages: list[int] | None = None) -> LayoutDocument:
        url = f"{self.endpoint}/documentintelligence/documentModels/prebuilt-layout:analyze"
        params = {"api-version": API_VERSION}
        if pages:
            params["pages"] = ",".join(str(p) for p in pages)
        headers = {"Ocp-Apim-Subscription-Key": self.key}
        body = {"base64Source": base64.b64encode(pdf_bytes).decode()}
        async with httpx.AsyncClient(timeout=self.timeout) as client:
            r = await client.post(url, params=params, headers=headers, json=body)
            r.raise_for_status()
            op_url = r.headers["Operation-Location"]
            for _ in range(120):
                await asyncio.sleep(1.0)
                s = await client.get(op_url, headers=headers)
                s.raise_for_status()
                data = s.json()
                if data["status"] == "succeeded":
                    return self._to_layout(data["analyzeResult"])
                if data["status"] == "failed":
                    raise RuntimeError(f"Azure DI failed: {data.get('error')}")
        raise TimeoutError("Azure DI analysis timed out")

    @staticmethod
    def _to_layout(result: dict[str, Any]) -> LayoutDocument:
        out: list[LayoutPage] = []
        for page in result.get("pages", []):
            w, h = float(page["width"]), float(page["height"])
            words = page.get("words", [])
            lines: list[Line] = []
            confs: list[float] = []
            for i, ln in enumerate(page.get("lines", []), start=1):
                poly = ln.get("polygon") or [0, 0, 0, 0, 0, 0, 0, 0]
                xs, ys = poly[0::2], poly[1::2]
                # line confidence = mean of word confidences whose span lies inside the line span
                spans = ln.get("spans", [])
                lc = [wd["confidence"] for wd in words for sp in spans
                      if sp["offset"] <= wd["span"]["offset"] < sp["offset"] + sp["length"]]
                conf = sum(lc) / len(lc) if lc else 0.9
                confs.append(conf)
                lines.append(Line(key=line_key(page["pageNumber"], i), text=ln["content"], confidence=conf,
                                  bbox=(min(xs) / w, min(ys) / h, max(xs) / w, max(ys) / h)))
            unit_scale = 72.0 if page.get("unit") == "inch" else 1.0
            out.append(LayoutPage(page_no=page["pageNumber"], width_pt=w * unit_scale, height_pt=h * unit_scale,
                                  rotation=int(page.get("angle") or 0), text_source="scanned", engine="azure_di",
                                  lines=lines, mean_confidence=sum(confs) / len(confs) if confs else 0.0,
                                  cost_usd=PRICE_PER_PAGE_USD))
        return LayoutDocument(pages=out)
