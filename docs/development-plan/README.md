# TradeEagle — Development Plan

Developer-ready plan for an automated trade-document verification and compliance SaaS (Document Checking Engine, Client Portal, Trade Analytics).

## Files

| File | Contents |
|---|---|
| [01-usecases-00-04.md](01-usecases-00-04.md) | UC0 Foundation · UC1 Ingestion · UC2 OCR & layout · UC3 Classification & extraction · UC4 LC / SWIFT parsing |
| [02-usecases-05-09.md](02-usecases-05-09.md) | UC5 Rules engine · UC6 Sanctions & compliance · UC7 Examiner workbench · UC8 Client portal · UC9 Analytics |
| [03-usecases-10-13.md](03-usecases-10-13.md) | UC10 Security & audit · UC11 Integrations · UC12 AI quality · UC13 Deployment & go-live |
| [04-architecture-schemas-prompts.md](04-architecture-schemas-prompts.md) | Architecture (Mermaid), DB schema, JSON schemas, LLM prompts |
| [05-roadmap-cost-risks-dod.md](05-roadmap-cost-risks-dod.md) | Phased roadmap with week-by-week timeline, LLM cost model, top 10 risks, MVP Definition of Done |

## Effort summary

| UC | Name | Tasks | Dev-days | MVP? |
|---|---|---|---|---|
| 0 | Project setup & foundation | 12 | 26 | Yes |
| 1 | Document ingestion & preprocessing | 10 | 23 | Yes (email ingestion → P2) |
| 2 | OCR & layout extraction | 8 | 21 | Yes (CPU fallback → P3) |
| 3 | Classification & structured extraction | 8 | 24 | Yes |
| 4 | LC / SWIFT parsing | 8 | 21 | Yes (MT734/750 generation → P2) |
| 5 | Rules engine & discrepancy detection | 14 | 40 | Yes (bank-editable rules → P2) |
| 6 | Compliance & sanctions screening | 9 | 24 | Partial (TBML → P2) |
| 7 | Examiner review workbench | 8 | 21 | Yes |
| 8 | Client portal | 8 | 23 | Partial (AI assistant → P2) |
| 9 | Trade analytics & reporting | 8 | 23 | Partial (NL2SQL → P2/P3) |
| 10 | Security, multi-tenancy & audit | 10 | 27 | Yes (certification → P2/P3) |
| 11 | Integrations & APIs | 6 | 17 | Partial (back-office adapters → P2) |
| 12 | Evaluation, QA & AI quality | 8 | 24 | Yes |
| 13 | Deployment, ops & go-live | 9 | 26 | Yes (on-prem packaging → P3) |
| | **Total** | **126** | **340** | MVP ≈ 225 dev-days |

Estimates are for one developer at normal pace and exclude code review and meeting overhead. Plan on about 21 productive dev-days per week for the 5 engineers.

## Stack decisions (refinements to the preferred stack)

| Area | Decision | Why |
|---|---|---|
| Backend | Keep Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async) + Alembic. Use **Celery + Redis** for MVP; keep task code framework-agnostic so it can move to Temporal in Phase 3 if workflows get long-running. | The team already knows Celery. Temporal is worth it only once multi-day human-in-the-loop workflows need durable timers. |
| Monorepo tooling | **uv** workspaces for Python, **pnpm** workspaces + Turborepo for TS. | Fast and reproducible lockfiles. |
| SWIFT parsing | **Custom Python parser** (Prowide is Java). Optionally run Prowide Core in a JVM sidecar for SR-year validation in Phase 2. | Avoids a JVM in the hot path. The MT7xx subset is small and well specified. |
| Rules engine | **Python rule modules** for logic, plus **GoRules Zen (`zen-engine` Python bindings) JSON decision tables** for bank-tunable parameters (tolerances, severity, waivable flags). Drools: no. | Developers write and test rules in Python. Business users edit tables, not code. |
| LLM layer | Own `LLMProvider` interface. **LiteLLM SDK (library, not proxy)** inside the adapter, plus native SDK adapters (e.g. `anthropic`) where you need provider-specific features (PDF input, citations, prompt caching). | LiteLLM handles routing and fallbacks. Native SDKs expose features LiteLLM lags on. |
| Tracing / eval | **Langfuse self-hosted** in the same region as the tenant data. | Prompts and outputs contain trade data, so SaaS Langfuse would break residency. |
| Analytics | MVP: **Postgres read replica + dbt-postgres + embedded Recharts dashboards**. Phase 2: **ClickHouse** via Debezium CDC. Metabase for internal ops only. | Avoids running a second database before there is volume. Embedded dashboards keep tenant isolation in your own API. |
| Vector store | **pgvector** (HNSW) in the main Postgres, separate schema. | The knowledge base is small (<50k chunks). No extra infrastructure. |
| Annotation | **Label Studio** (self-hosted) for the golden dataset. | Supports bbox + text labels and exports JSON. |
| Virus scanning | **ClamAV** (clamd sidecar) + optional cloud scanner (Defender for Storage / GuardDuty Malware Protection for S3). | ClamAV is CPU-only and runs on-prem. |
| Auth | Keycloak. **One realm per bank tenant** plus a shared "corporates" realm with organisations (Keycloak Organizations feature). | Banks want their own IdP federation. Corporates are numerous and small. |

## Model tiering (initial; validate on the golden set)

| Task | Default model | Fallback |
|---|---|---|
| Page/document classification | `claude-haiku-5-5` (cheap, fast) | Azure OpenAI / Gemini Flash equivalent |
| Structured extraction, LC condition parsing | `claude-opus-5-5` at `effort: low`, or `claude-sonnet-5-5` if it matches accuracy on the golden set | GPT / Gemini Pro class |
| Semantic checks (goods description, Art. 14(d)/(e), 18(c)) | `claude-opus-5-5` at `effort: medium` | Sonnet class |
| Vision second reader | Same extraction model with image/PDF input | Gemini / GPT vision |
| Explanations, client AI assistant, NL2SQL | `claude-sonnet-5-5` | — |

Pick the final model per route by running the eval harness (UC12). All model IDs live in config, never in code.
