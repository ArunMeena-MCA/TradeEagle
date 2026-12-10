"""Dashboard verification API end to end (offline mock AI): upload the sample LC pack, check grid + details."""
from pathlib import Path

API = "/api/v1"
DOCS = Path(__file__).resolve().parents[3] / "samples" / "lc_docs"


async def login(client, email, roles):
    r = await client.post(f"{API}/auth/dev-token", json={"email": email, "roles": roles})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def test_upload_pack_and_inspect(client):
    h = await login(client, "examiner@demo-bank.test", ["examiner"])
    files = [("files", (p.name, p.read_bytes(), "application/pdf"))
             for p in sorted(DOCS.glob("0[1-8]_*.pdf"))]
    files.append(("files", ("notes.txt", b"hello", "text/plain")))
    r = await client.post(f"{API}/verification/documents?wait=true", headers=h, files=files,
                          data={"pack_name": "Al Noor / Riya - ILC-2026-000101"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["pack"]["name"].startswith("Al Noor")
    assert body["rejected"] == [{"filename": "notes.txt", "reason": body["rejected"][0]["reason"]}]
    pack_id = body["pack"]["id"]

    grid = (await client.get(f"{API}/verification/documents?pack_id={pack_id}", headers=h)).json()
    rows = {row["filename"]: row for row in grid["items"]}
    assert len(rows) == 8
    assert all(row["status"] in ("verified", "suspicious") for row in rows.values()), rows
    assert all(row["stage"] == "done" and row["stage_at"] for row in rows.values())
    types = {fn.split("_", 1)[1].rsplit(".", 1)[0]: row["doc_type"] for fn, row in rows.items()}
    assert types["LC_Application_Form"] == "lc_application"
    assert types["Proforma_Invoice"] == "proforma_invoice"
    assert types["Import_Permit"] == "import_permit"
    assert types["Trade_Licence"] == "trade_licence"
    assert types["Board_Resolution"] == "board_resolution"
    assert types["Commercial_Invoice"] == "commercial_invoice"
    assert types["Bill_of_Lading_Sea"] == "bill_of_lading"
    lc_row = rows["01_LC_Application_Form.pdf"]
    assert lc_row["page_from"] == 1 and lc_row["page_to"] == 2  # page 2 merged into the application

    detail = (await client.get(f"{API}/verification/documents/{lc_row['id']}", headers=h)).json()
    assert detail["pages"] and detail["pages"][0]["lines"][0]["bbox"]
    assert detail["results"] and {"rule_id", "outcome", "message", "evidence"} <= set(detail["results"][0])
    assert detail["manual_checks"] and len(detail["file_info"]["sha256"]) == 64
    assert detail["file_info"]["text_source"] == "native"
    assert (await client.get(f"{API}/verification/documents/{lc_row['id']}/file", headers=h)).content[:4] == b"%PDF"

    packs = (await client.get(f"{API}/verification/packs", headers=h)).json()
    assert packs[0]["counts"]["documents"] == 8 and packs[0]["counts"]["processing"] == 0

    r = await client.post(f"{API}/verification/documents/{lc_row['id']}/review", headers=h,
                          json={"decision": "verified", "note": "Signatures checked against card"})
    assert r.status_code == 200 and r.json()["review"]["decision"] == "verified"

    rules = (await client.get(f"{API}/verification/rules", headers=h)).json()
    assert len(rules) == 72

    assert (await client.post(f"{API}/verification/packs/{pack_id}/reverify?wait=true", headers=h)
            ).json() == {"status": "done"}


async def test_multi_document_pdf_is_split_and_duplicates_flagged(client):
    h = await login(client, "examiner@demo-bank.test", ["examiner"])
    pack_pdf = (DOCS / "Import_LC_Complete_Document_Pack.pdf").read_bytes()
    r = await client.post(f"{API}/verification/documents?wait=true", headers=h,
                          files=[("files", ("pack.pdf", pack_pdf, "application/pdf"))])
    first = r.json()["pack"]["id"]
    grid = (await client.get(f"{API}/verification/documents?pack_id={first}", headers=h)).json()
    assert grid["total"] == 14  # 15 pages -> 14 documents (LC application spans 2 pages)
    r = await client.post(f"{API}/verification/documents?wait=true", headers=h,
                          files=[("files", ("pack-again.pdf", pack_pdf, "application/pdf"))])
    second = r.json()["pack"]["id"]
    grid = (await client.get(f"{API}/verification/documents?pack_id={second}", headers=h)).json()
    any_doc = grid["items"][0]["id"]
    detail = (await client.get(f"{API}/verification/documents/{any_doc}", headers=h)).json()
    dup = next(x for x in detail["results"] if x["rule_id"] == "VR-005")
    assert dup["outcome"] == "warn" and "pack.pdf" in dup["message"]


async def test_quota_exhaustion_stops_fast_and_rerun_retries(client):
    from te_ai.llm.base import ProviderError
    from te_engine.services import get_services

    class QuotaExhausted:
        name = "mock"
        calls = 0

        async def complete(self, req):
            QuotaExhausted.calls += 1
            raise ProviderError("gemini client error 429: RESOURCE_EXHAUSTED quota exceeded")

    h = await login(client, "examiner@demo-bank.test", ["examiner"])
    gw = get_services().gateway
    real = gw.providers["mock"]
    gw.providers["mock"] = QuotaExhausted()
    try:
        files = [("files", (p.name, p.read_bytes(), "application/pdf"))
                 for p in sorted(DOCS.glob("0[0-3]_*.pdf"))]  # index first: needs the AI to classify
        r = await client.post(f"{API}/verification/documents?wait=true", headers=h, files=files)
        pack_id = r.json()["pack"]["id"]
        rows = (await client.get(f"{API}/verification/documents?pack_id={pack_id}", headers=h)).json()["items"]
        assert all(x["status"] == "failed" for x in rows)
        assert all("quota" in x["error"].lower() for x in rows)
        assert QuotaExhausted.calls <= 2  # stopped after the first quota error instead of retrying every file
    finally:
        gw.providers["mock"] = real
    r = await client.post(f"{API}/verification/packs/{pack_id}/reverify?wait=true", headers=h)
    assert r.status_code == 200
    rows = (await client.get(f"{API}/verification/documents?pack_id={pack_id}", headers=h)).json()["items"]
    assert all(x["status"] in ("verified", "suspicious") for x in rows), [(x["filename"], x["status"]) for x in rows]
    assert any(x["doc_type"] == "lc_application" for x in rows)


async def test_retry_single_document(client):
    h = await login(client, "examiner@demo-bank.test", ["examiner"])
    pack_pdf = (DOCS / "Import_LC_Complete_Document_Pack.pdf").read_bytes()
    r = await client.post(f"{API}/verification/documents?wait=true", headers=h,
                          files=[("files", ("pack.pdf", pack_pdf, "application/pdf")),
                                 ("files", ("inv.pdf", (DOCS / "06_Commercial_Invoice.pdf").read_bytes(),
                                            "application/pdf"))])
    pack_id = r.json()["pack"]["id"]
    rows = (await client.get(f"{API}/verification/documents?pack_id={pack_id}", headers=h)).json()["items"]
    assert len(rows) == 15
    inv = next(x for x in rows if x["filename"] == "inv.pdf")
    r = await client.post(f"{API}/verification/documents/{inv['id']}/retry?wait=true", headers=h)
    assert r.json() == {"status": "done"}
    again = (await client.get(f"{API}/verification/documents/{inv['id']}", headers=h)).json()
    assert again["status"] in ("verified", "suspicious") and again["doc_type"] == "commercial_invoice"
    # retrying one part of a multi-document PDF re-reads the whole file and rebuilds its parts
    part = next(x for x in rows if x["filename"] == "pack.pdf" and x["page_from"] == 8)
    r = await client.post(f"{API}/verification/documents/{part['id']}/retry?wait=true", headers=h)
    assert r.status_code == 200
    rows = (await client.get(f"{API}/verification/documents?pack_id={pack_id}", headers=h)).json()["items"]
    assert len(rows) == 15 and sum(1 for x in rows if x["filename"] == "pack.pdf") == 14


async def test_only_examiner_role_exists(client):
    for role in ("checker", "corporate_user", "supervisor"):
        r = await client.post(f"{API}/auth/dev-token", json={"email": "x@demo-bank.test", "roles": [role]})
        assert r.status_code == 401, role
    assert (await client.get(f"{API}/verification/documents")).status_code == 401


async def test_mt700_text_credit_is_parsed_without_ai(client):
    h = await login(client, "examiner@demo-bank.test", ["examiner"])
    mt = DOCS / "12_LC_MT700_ILC-2026-000101.txt"
    r = await client.post(f"{API}/verification/documents?wait=true", headers=h,
                          files=[("files", (mt.name, mt.read_bytes(), "text/plain"))], data={"pack_name": "MT700"})
    assert r.status_code == 200 and r.json()["rejected"] == [], r.text
    pack_id = r.json()["pack"]["id"]
    row = (await client.get(f"{API}/verification/documents?pack_id={pack_id}", headers=h)).json()["items"][0]
    assert row["doc_type"] == "documentary_credit" and row["status"] == "verified", row
    d = (await client.get(f"{API}/verification/documents/{row['id']}", headers=h)).json()
    assert d["extraction"] == {"provider": "swift", "model": "mt700-parser"}
    fields = {f["name"]: f for f in d["fields"]} if isinstance(d["fields"], list) else d["fields"]
    amount = fields["amount"]
    assert "28000" in str(amount) and amount["bbox"], amount
    assert {x["rule_id"] for x in d["results"]} >= {"VR-018"}
    packs = (await client.get(f"{API}/verification/packs", headers=h)).json()
    ref = next(p for p in packs if p["id"] == pack_id)["reference"]
    assert ref["lc_number"] == "ILC-2026-000101"


async def test_delete_document_and_pack(client):
    h = await login(client, "examiner@demo-bank.test", ["examiner"])
    pack_pdf = (DOCS / "Import_LC_Complete_Document_Pack.pdf").read_bytes()
    inv_pdf = (DOCS / "06_Commercial_Invoice.pdf").read_bytes()
    r = await client.post(f"{API}/verification/documents?wait=true", headers=h, data={"pack_name": "to delete"},
                          files=[("files", ("pack.pdf", pack_pdf, "application/pdf")),
                                 ("files", ("inv.pdf", inv_pdf, "application/pdf"))])
    pack_id = r.json()["pack"]["id"]
    rows = (await client.get(f"{API}/verification/documents?pack_id={pack_id}", headers=h)).json()["items"]
    inv = next(x for x in rows if x["filename"] == "inv.pdf")
    part = next(x for x in rows if x["filename"] == "pack.pdf" and x["page_from"] == 8)
    other = next(x for x in rows if x["filename"] == "pack.pdf" and x["id"] != part["id"])

    r = await client.delete(f"{API}/verification/documents/{inv['id']}", headers=h)
    assert r.status_code == 200 and r.json()["pack"]["counts"]["documents"] == 14, r.text
    assert (await client.get(f"{API}/verification/documents/{inv['id']}", headers=h)).status_code == 404
    # deleting one part of a multi-document PDF keeps the other parts and the stored file they share
    assert (await client.delete(f"{API}/verification/documents/{part['id']}", headers=h)).status_code == 200
    assert (await client.get(f"{API}/verification/documents/{other['id']}/file", headers=h)).status_code == 200
    assert (await client.delete(f"{API}/verification/documents/{part['id']}", headers=h)).status_code == 404

    r = await client.delete(f"{API}/verification/packs/{pack_id}", headers=h)
    assert r.status_code == 200 and r.json() == {"deleted": True, "documents": 13}, r.text
    assert all(p["id"] != pack_id for p in (await client.get(f"{API}/verification/packs", headers=h)).json())
    assert (await client.get(f"{API}/verification/documents/{other['id']}", headers=h)).status_code == 404
    assert (await client.delete(f"{API}/verification/packs/{pack_id}", headers=h)).status_code == 404


async def test_upload_date_window_and_counts(client):
    from datetime import UTC, datetime, timedelta
    from urllib.parse import quote

    h = await login(client, "examiner@demo-bank.test", ["examiner"])
    files = [("files", (p.name, p.read_bytes(), "application/pdf")) for p in sorted(DOCS.glob("0[1-2]_*.pdf"))]
    r = await client.post(f"{API}/verification/documents?wait=true", headers=h, files=files,
                          data={"pack_name": "date window"})
    assert r.status_code == 200, r.text
    pack_id = r.json()["pack"]["id"]

    now = datetime.now(UTC)
    def win(a, b):
        return f"pack_id={pack_id}&uploaded_from={quote(a.isoformat())}&uploaded_to={quote(b.isoformat())}"

    today = win(now - timedelta(hours=1), now + timedelta(hours=1))
    past = win(now - timedelta(days=3), now - timedelta(days=2))

    grid = (await client.get(f"{API}/verification/documents?{today}", headers=h)).json()
    assert grid["total"] == 2
    assert (await client.get(f"{API}/verification/documents?{past}", headers=h)).json()["total"] == 0

    c = await client.get(f"{API}/verification/documents/counts?{today}", headers=h)
    assert c.status_code == 200, c.text
    body = c.json()
    assert body["documents"] == 2
    assert body["verified"] + body["suspicious"] + body["failed"] + body["processing"] == 2
    assert (await client.get(f"{API}/verification/documents/counts?{past}", headers=h)).json()["documents"] == 0
