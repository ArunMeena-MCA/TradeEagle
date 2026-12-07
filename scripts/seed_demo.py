"""Seed a running API with the sample LC document pack (samples/lc_docs, PDFs + the MT700 .txt) as one pack.

    python scripts/seed_demo.py --api http://localhost:8000
"""
from __future__ import annotations

import argparse
from pathlib import Path

import httpx

DOCS = Path(__file__).resolve().parents[1] / "samples" / "lc_docs"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--pack", default="Sample pack - Al Noor / Riya Handicrafts")
    args = ap.parse_args()
    api = f"{args.api}/api/v1"
    with httpx.Client(timeout=600) as c:
        tok = c.post(f"{api}/auth/dev-token", json={"email": "examiner@demo-bank.test", "roles": ["examiner"]})
        tok.raise_for_status()
        h = {"Authorization": f"Bearer {tok.json()['access_token']}"}
        mime = {".pdf": "application/pdf", ".txt": "text/plain"}  # .txt = the SWIFT MT700 credit
        files = [("files", (p.name, p.read_bytes(), mime[p.suffix])) for p in sorted(DOCS.glob("[0-9]*.*"))
                 if p.suffix in mime]
        r = c.post(f"{api}/verification/documents", headers=h, files=files, data={"pack_name": args.pack})
        r.raise_for_status()
        body = r.json()
        print(f"pack {body['pack']['id']}: {len(files)} files uploaded, processing in the background")


if __name__ == "__main__":
    main()
