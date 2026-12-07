# TradeEagle

AI-assisted **verification and validation of trade documents** for bank examiners.
Upload the documents of one trade deal; each one is read, classified, extracted and checked against a 63-rule
rulebook and against the other documents in its pack. LLMs **extract** only; a **deterministic rules engine**
(UCP 600 / ISBP 745 / ISBP 821 based) decides what passes; the **examiner** confirms or overrides the verdict. Every extracted
value and every check carries its evidence (page + bounding box), and every action is written to a tamper-evident
audit log.

Current scope: document verification only, with a single role (**examiner**). LC import, presentation
examination, maker-checker, refusal notices, the client portal and analytics have been removed; more roles will be
added when they are needed.

- REST contract: [docs/api-contract-verification.md](docs/api-contract-verification.md)
- The issued credit can be uploaded as a **SWIFT MT700 `.txt`**: it is parsed tag by tag (no LLM) and becomes the
  source of truth every other document is checked against. Tag mapping: [docs/mt700-mapping.md](docs/mt700-mapping.md)
- Rulebook: [docs/rulebook.md](docs/rulebook.md) · UCP 600 / ISBP 745 checklist coverage: [docs/ucp-isbp-coverage.md](docs/ucp-isbp-coverage.md) · issuer sources for manual checks: [docs/verification-sources.md](docs/verification-sources.md)
- UAE–India corridor research: [docs/uae-india-corridor.md](docs/uae-india-corridor.md)

## Setup guide

The commands are for **PowerShell on Windows**, run from the repository root. They work the same in a macOS/Linux
shell, except that `Copy-Item` is `cp`.

### 1. Install the prerequisites (once)

| Tool | Version | Install |
|---|---|---|
| Python | 3.12 or newer | <https://www.python.org/downloads/> (or let uv install it) |
| uv | latest | `winget install astral-sh.uv` |
| Node.js | 20 LTS or newer | `winget install OpenJS.NodeJS.LTS` |
| Git | any | `winget install Git.Git` |
| Docker Desktop | optional, full stack only | <https://www.docker.com/products/docker-desktop/> |

Check them in a **new** terminal:

```powershell
python --version
uv --version
node --version
npm --version
```

### 2. Get the code and install the dependencies

```powershell
git clone <repository-url> TradeEagle
cd TradeEagle
uv sync --all-packages
npm install
```

`uv sync` creates `.venv` with every Python package. `npm install` installs the web app and the shared TS packages.

### 3. Create the configuration files

```powershell
Copy-Item .env.example .env
Copy-Item apps/web-bank/.env.example apps/web-bank/.env.local
```

- `.env` configures the **API**. The defaults run fully offline: SQLite in `.data/`, encrypted local file storage,
  the pipeline in-process and the **mock** AI (no key needed, no cost). Every setting is documented in
  `packages/py-core/src/te_core/config.py`.
- `apps/web-bank/.env.local` tells the **web app** where the API is (`NEXT_PUBLIC_API_URL=http://localhost:8000`).
  Without it the web app looks for the API on port 8010.
- To try the sample documents, which are marked SAMPLE and carry illustrative dates, set
  `VERIFICATION_TRAINING_MODE=true` in `.env`. Leave it `false` for real documents.

### 4. Start the API (terminal 1)

```powershell
uv run uvicorn te_api.main:app --reload --port 8000
```

The SQLite database and its tables are created on first start. Check it at <http://localhost:8000/docs>.

### 5. Start the web app (terminal 2)

```powershell
npm run dev:bank
```

Open <http://localhost:3000>, sign in on the dev login page with any e-mail (tenant `demo-bank`, role
**Examiner**).

### 6. Load the sample pack (terminal 3, optional)

```powershell
uv run python scripts/seed_demo.py
```

This uploads `samples/lc_docs` (the PDFs and the MT700 `12_LC_MT700_ILC-2026-000101.txt`) as one pack. Watch it go
through the pipeline on the dashboard. You can also drag files onto the upload card yourself: PDF, JPEG, PNG,
TIFF, ZIP, or a SWIFT MT700 as `.txt`. Put all documents of one deal, including the MT700, in the **same pack**.

### 7. Switch from the mock AI to Gemini

The mock AI only proves the pipeline works; its extraction is rough. For real extraction, edit `.env`:

```dotenv
LLM_PROVIDER_DEFAULT=gemini
GEMINI_API_KEY=<your key from https://aistudio.google.com/apikey>
GEMINI_MODEL=gemini-3.8-flash
# Optional: a different model for one step, e.g. {"extraction": "<model id>"}
# GEMINI_MODEL_OVERRIDES={}
# Prices for the AI-usage page, USD per 1M tokens: [input, output, cached input]
LLM_PRICES_JSON={"gemini-3.8-flash": [0.75, 3.75, 0.075]}
```

Then check the key and the exact model ids it can use:

```powershell
uv run python scripts/list_gemini_models.py
```

Restart the API (step 4) after any change to `.env`.

- **Use a billed (paid-tier) key for real bank documents.** On the free tier Google may use prompts to improve its
  products, so use it only with sample or anonymised documents.
- Pay-as-you-go has no hard limit: set a **budget alert** in Google Cloud Billing and a daily request quota on the
  Gemini API.
- Measured usage is about **1,600 input + 800 output tokens per page**, roughly $0.005 per page on Gemini 3.8 Flash.
  The MT700 `.txt` is parsed without AI and costs nothing.
- If Gemini returns quota errors (429), the documents show as failed: use **Re-run checks** once quota is back.
- Claude later: set `LLM_PROVIDER_DEFAULT=anthropic` and `ANTHROPIC_API_KEY`; the routes are already in
  `.env.example`.

### 8. Run the tests and checks

```powershell
uv run pytest
uv run ruff check packages apps/api apps/worker
npm run lint
npm run typecheck
```

Regenerate the generated docs after changing rules or the MT700 mapping:

```powershell
uv run python scripts/export_rulebook.py
```

This writes `docs/rulebook.md` and `docs/mt700-mapping.md`.

### 9. Full stack in Docker (optional)

Postgres with row-level security, Redis + Celery worker, MinIO, Keycloak and ClamAV:

```powershell
docker compose -f infra/compose/docker-compose.yml up --build
```

| Service | URL / port |
|---|---|
| Web app | <http://localhost:3000> |
| API | <http://localhost:8000> |
| Keycloak | <http://localhost:8080> |
| MinIO console | <http://localhost:9001> |
| Postgres / Redis / ClamAV | 5432 / 6379 / 3310 |

Stop it with `docker compose -f infra/compose/docker-compose.yml down` (add `-v` to delete its data too). If
[just](https://github.com/casey/just) is installed, the `justfile` has shortcuts: `just setup`, `just api`,
`just web-bank`, `just seed`, `just test`, `just lint`, `just up`.

### Troubleshooting

| Symptom | Fix |
|---|---|
| Web app shows "API offline" or requests fail | The API must be running on the port in `apps/web-bank/.env.local` (default 8000). Restart `npm run dev:bank` after editing that file. |
| CORS error in the browser console | The web app is not on <http://localhost:3000>. Add its origin to `CORS_ORIGINS` in `.env`, e.g. `CORS_ORIGINS=["http://localhost:3000","http://localhost:3001"]`. |
| `Cannot find module './NNN.js'` in the web app | The `.next` build folder is stale. Stop the web app, run `Remove-Item -Recurse -Force apps/web-bank/.next`, start it again. |
| `Address already in use` | Another process uses the port: stop it, or start on another port and update `.env.local` / `CORS_ORIGINS`. |
| Sample documents are all "Suspicious" with SAMPLE/date warnings | Set `VERIFICATION_TRAINING_MODE=true` in `.env` and restart the API. |
| A `.txt` upload is rejected | Only SWIFT MT700 text is accepted (lines such as `:20:` / `:32B:`). |
| Start again with an empty database | Stop the API and delete the `.data` folder: `Remove-Item -Recurse -Force .data`. |

## The examiner workspace

The web app (`apps/web-bank`) is a dark, spatial UI built to show what the platform is doing at every moment.

- **Command center** (`/dashboard`)
  - **Live pipeline**: six nodes (Queued → Reading → Classifying → Extracting → Checking → Verdict) with a live
    count of documents in each step. Particles flow along the connectors while work is moving.
  - **Upload portal**: choose or name a pack (one pack = one trade deal) and drop PDFs, images, ZIPs or an MT700 `.txt`. A
    multi-document PDF is split automatically. Put the **MT700** (or, without one, the LC application) in the same
    pack; it is the reference for the cross-checks.
  - **KPI tiles**: documents, verified, suspicious, and in pipeline / failed. Click a tile to filter the stream.
  - **Document stream**: each document has a score ring, a per-document stage tracker, check counts, a verdict
    and a retry button.
  - **Live activity**: a feed of every step change as it happens.
- **Document view** (`/dashboard/documents/<id>`)
  - A large stage timeline.
  - A summary: **why it is verified**, **what is doubtful** and **what to check manually** (with the institution
    to verify with).
  - The PDF with field and evidence overlays.
  - Tabs for checks, extracted data, OCR text and file forensics.
  - **Confirm verified / Mark suspicious** buttons; each decision needs a note and is written to the audit log.
- **AI usage** (`/dashboard/ai-usage`): every LLM call with its state (succeeded, fallback, invalid output,
  provider error, refused), tokens in/out, estimated cost, latency, the document it was for and, for failures, the
  reason, with failures grouped by error. Click a call to see its redacted prompt and the raw response.
  Charts show calls and tokens over the selected window (24 h, 7 days, 30 days or all time).
- **Rulebook** (`/dashboard/rules`): every rule, filterable by severity and searchable by id, title, document
  type or UCP/ISBP reference.

Motion respects the operating system's *reduce motion* setting. The dashboard polls every 3 s while anything is in
the pipeline. Each pipeline step is committed separately (`stage`, `stage_at` on the document), so the UI shows
real progress, not an estimate.

## Repository layout

| Path | What it is |
|---|---|
| `packages/py-core` | config, async DB + tenant filter, ORM models, hash-chained audit, AES-GCM crypto, object storage, JWT/RBAC (examiner only) |
| `packages/py-domain` | Pydantic models for trade documents (`Evidenced` values), layout, deterministic normalisers |
| `packages/py-ai` | provider-agnostic `LLMGateway` (Anthropic, Gemini, LiteLLM, Mock), prompt registry, PII redaction, native-PDF + Azure DI OCR, classification, extraction, **grounding** |
| `packages/py-rules` | the verification rulebook (`te_rules.verification`), including the sanctions rule VR-063 |
| `packages/py-screening` | sanctions fuzzy matching used by the rulebook |
| `packages/py-engine` | file intake (magic bytes, ZIP, ClamAV) and the verification pipeline with stage tracking |
| `apps/api` | FastAPI app (auth + verification routers), Alembic migrations (RLS policies, append-only audit trigger) |
| `apps/worker` | Celery worker: `process_verification_pack` |
| `apps/web-bank` | Next.js examiner workspace; `packages/ts-ui` (dark UI kit, PdfViewer with evidence overlays), `packages/ts-api-client` |
| `prompts/` | versioned prompt YAML (`classify.page`, `extract.document`) |
| `infra/` | Dockerfile, docker-compose, Keycloak realm, Helm chart (KEDA autoscaling) |

## How a document is verified

1. **Intake (Queued)**: each file is checked by magic bytes, de-duplicated (SHA-256), expanded from ZIP,
   virus-scanned and stored encrypted under a tenant prefix.
2. **Reading**: the PDF text layer is read directly (free and exact); only scanned pages go to cloud OCR. Every
   line gets a citation key (`p2-l017`) and a normalised bounding box.
3. **Classifying**: an unambiguous title is classified by rules at no cost. Other pages go to a small model, and
   pages are grouped into logical documents.
4. **Extracting**: the LLM returns values **exactly as printed**, each with the line keys it came from. Code then
   normalises each value and **grounds** it: it checks the value is really on those lines and works out the page
   and bounding box itself. A value that can't be found on the page is flagged for review.
5. **Checking**: the rulebook checks each document on its own and against the other documents in its pack. Items
   that can't be confirmed from the document alone (registry look-ups, signatures, originals) become **manual
   checks**.
6. **Verdict**: a document is **Verified** if every applicable rule passed and **Suspicious** otherwise. The
   examiner can confirm or override the verdict with a note.

## Verified

- `pytest`: 78 tests (PII redaction, grounding, extraction, the UCP 600 / ISBP 745 checks, MT700 parsing, the verification API including stage tracking and the
  examiner-only role, tenant isolation, and the audit chain). `ruff` is clean.
- `apps/web-bank` passes `tsc`, `eslint` and `next build`. It was also checked live against the API with the mock
  provider: login, upload, pipeline, document view, rulebook, and phone width.

## Not built yet

- Keycloak OIDC login in the web app (the dev-token seam is in place; the API already validates RS256 JWKS tokens).
- Issuer API integrations for the UAE–India corridor (see [docs/uae-india-corridor.md](docs/uae-india-corridor.md)).
- Roles beyond examiner; a vision-model second reader; Presidio NER redaction.
- Per-tenant KMS keys, data-retention jobs, Terraform, Langfuse tracing.
- **Domain sign-off:** ISBP 821 paragraph numbers in rule references are indicative and must be confirmed against
  the licensed ICC text. Real-model accuracy has to be measured on anonymised documents before any pilot.
