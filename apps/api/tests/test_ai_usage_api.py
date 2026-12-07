"""AI usage API: every LLM call is listed with its state, tokens and document; failures are grouped by reason."""
from pathlib import Path

from te_api.routers.ai_usage import failure_reason

API = "/api/v1"
DOCS = Path(__file__).resolve().parents[3] / "samples" / "lc_docs"


async def login(client):
    r = await client.post(f"{API}/auth/dev-token", json={"email": "examiner@demo-bank.test", "roles": ["examiner"]})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_failure_reason_masks_ids_and_numbers():
    a = failure_reason("gemini client error 429: quota for project 123456 exceeded\nTraceback ...")
    b = failure_reason("gemini client error 429: quota for project 987654 exceeded")
    assert a == b == "gemini client error 429: quota for project # exceeded"  # status code kept, id masked
    assert failure_reason(None) == "No error message recorded"


async def test_calls_summary_and_failures(client):
    from te_ai.llm.base import ProviderError
    from te_engine.services import get_services

    h = await login(client)
    invoice = (DOCS / "06_Commercial_Invoice.pdf").read_bytes()
    r = await client.post(f"{API}/verification/documents?wait=true", headers=h,
                          files=[("files", ("inv.pdf", invoice, "application/pdf"))])
    doc_id = r.json()["documents"][0]["id"]

    class Down:
        name = "mock"

        async def complete(self, req):
            raise ProviderError("upstream 503: service unavailable")

    gw = get_services().gateway
    real = gw.providers["mock"]
    gw.providers["mock"] = Down()
    try:
        await client.post(f"{API}/verification/documents?wait=true", headers=h,
                          files=[("files", ("bl.pdf", (DOCS / "08_Bill_of_Lading_Sea.pdf").read_bytes(),
                                            "application/pdf"))])
    finally:
        gw.providers["mock"] = real

    calls = (await client.get(f"{API}/ai-usage/calls?days=0", headers=h)).json()
    assert calls["total"] >= 2
    ok_call = next(c for c in calls["items"] if c["ok"])
    assert ok_call["document"]["id"] == doc_id or ok_call["document"]["filename"] in ("inv.pdf", "bl.pdf")
    assert ok_call["total_tokens"] == ok_call["input_tokens"] + ok_call["output_tokens"]

    failed = (await client.get(f"{API}/ai-usage/calls?days=0&status=failed", headers=h)).json()
    assert failed["total"] >= 1
    f = failed["items"][0]
    assert f["status"] == "provider_error" and "503" in f["failure_reason"]
    assert f["document"]["filename"] == "bl.pdf"

    summary = (await client.get(f"{API}/ai-usage/summary?days=7", headers=h)).json()
    t = summary["totals"]
    assert t["calls"] == t["succeeded"] + t["failed"] and t["failed"] >= 1 and t["documents"] >= 2
    assert t["total_tokens"] == t["input_tokens"] + t["output_tokens"]
    assert any(r["reason"].startswith("upstream 503") for r in summary["failure_reasons"])
    assert {x["route"] for x in summary["by_route"]} <= {"classification", "extraction"}
    assert summary["window"]["granularity"] == "day"
    assert len(summary["timeline"]) in (7, 8)  # every day of the window, empty ones included
    assert sum(b["calls"] for b in summary["timeline"]) == t["calls"]

    detail = (await client.get(f"{API}/ai-usage/calls/{ok_call['id']}", headers=h)).json()
    assert detail["request"] and detail["response"] is not None and detail["prompt_hash"]

    by_doc = (await client.get(f"{API}/ai-usage/calls?days=0&document_id={doc_id}", headers=h)).json()
    assert by_doc["total"] >= 1 and all(c["document"]["id"] == doc_id for c in by_doc["items"])
