# Hisn (حصن) — Secure Bilingual Knowledge Assistant

**Access-aware RAG with PII redaction and prompt-injection defense for Arabic and English company documents.**

Hisn (Arabic for "fortress") is a multi-tenant question-answering assistant. Employees ask questions in Arabic or English and get answers that are **cited to the page**, **limited to what each user is allowed to read**, and **measured end to end**.

> Graduation project — Generative AI Diploma 2026
> Instructor: Mahmoud Yahia · Mentor: Ahmed Elhefnawy

---

## Why Hisn

| Problem | How Hisn addresses it |
|---|---|
| Arabic/English mixed documents retrieve poorly | BGE-M3 multilingual embeddings, Arabic text normalization, cross-language retrieval |
| Users cannot verify LLM answers | Page-level citations and a "not found in your documents" refusal |
| Access leakage between tenants and teams | Tenant, role and group filters applied **inside the retrieval SQL query**, before ranking |
| Sensitive data sent to a third-party LLM | PII redaction gateway on every outbound prompt (Presidio + Arabic/Egyptian patterns) |
| Hidden instructions in documents; no measurement | Two-layer injection guard, RAGAS evaluation and Langfuse tracing |

## Features

- **Page-aware ingestion** — PyMuPDF extracts text per page, detects language, and splits it into ~500-token chunks that keep document ID, page, tenant and access group.
- **Bilingual retrieval** — BGE-M3 (runs locally) embeds chunks and questions in one vector space; pgvector returns top-k by cosine similarity. An Arabic question can retrieve an English passage and the reverse.
- **Tenant and role-aware access** — JWT carries user, tenant and role. Every retrieval query includes `tenant_id = :t AND group_id IN (:user_groups)`. Every served or denied request is written to an audit log.
- **Cited answers** — numbered chunks go into the prompt; the model returns JSON (`answer`, `citations[doc, page]`) validated with Pydantic. Weak evidence produces a "not found" answer.
- **PII redaction gateway** — Presidio plus custom regex (Egyptian mobile numbers, 14-digit national IDs, emails, names). Entities become placeholders such as `[PHONE_1]` and are restored in the final answer only for authorized users.
- **Prompt-injection defense** — Layer 1: pattern rules for known override phrases in Arabic and English. Layer 2: an LLM judge classifies suspicious chunks. Flagged chunks are quarantined for admin review, and retrieved text is marked as untrusted data in the system prompt.
- **Observability and evaluation** — Langfuse traces latency, tokens and cost for each pipeline step; a RAGAS harness and pytest suites run quality, leakage, PII and injection tests.

## Architecture

```
QUERY PATH
 React UI ──► FastAPI (JWT + RBAC) ──► Injection Guard ──► ACL Retriever ──► PII Gateway ──► LLM Provider
   ▲            tenant context           rules + judge      pgvector +          redact          ^
   └──────────────────────── answer + page citations ◄──────  tenant/group filter ◄──────────────────┘

INGESTION PATH
 PDF upload (admin) ──► Parser (PyMuPDF) ──► Chunker (~500 tok + injection scan) ──► Embedder (BGE-M3) ──► PostgreSQL + pgvector

QUALITY
 Langfuse (traces, tokens, cost, latency)  ·  Evaluation harness (RAGAS + pytest) calling POST /query
```

Request flow: **① question → ② screen → ③ retrieve allowed chunks → ④ redact → ⑤ generate → ⑥ cited answer**

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | React + Vite |
| Backend | Python, FastAPI, Pydantic |
| Auth | JWT, bcrypt, role checks |
| Database | PostgreSQL + pgvector (vectors and access metadata in one store) |
| Parsing | PyMuPDF |
| Embeddings | BGE-M3 via sentence-transformers (local) |
| LLM | GROQ  |
| Privacy | Microsoft Presidio + custom Arabic/Egyptian regex |
| Observability | Langfuse (self-hosted) |
| Evaluation | RAGAS, pytest |
| Deployment | Docker Compose |

**Design decision:** pgvector instead of a separate vector database keeps one data service, and tenant isolation becomes a SQL `WHERE` clause that is easy to audit.

## Getting started

### Prerequisites
- Docker and Docker Compose
- An API key for the LLM provider (GROQ)

### Run

```bash
git clone https://github.com/omargamal233/hisn.git
cd hisn

cp .env.example .env        # then fill in the values below
docker compose up --build
```

`.env` (example — adjust names to match your `.env.example`):

```env
LLM_PROVIDER=openai          # or gemini
OPENAI_API_KEY=your_key
JWT_SECRET=change_me
DATABASE_URL=postgresql://...
LANGFUSE_PUBLIC_KEY=...
LANGFUSE_SECRET_KEY=...
```

Containers: `web` · `api` · `postgres` · `langfuse`. The LLM key is held only by `api`.

### Demo data
Seed data creates 3 demo tenants with Arabic and English documents.

<!-- TODO: add the exact seed command and demo logins -->

## API

| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/login` | Returns a JWT for the user |
| POST | `/ingest` | Admin uploads a PDF; parsed, chunked, embedded and stored |
| POST | `/query` | Returns a cited answer for the caller's tenant and groups |

<!-- TODO: confirm endpoint names and add request/response examples -->

Example response from `/query`:

```json
{
  "answer": "...",
  "citations": [{ "doc": "HR_Handbook.pdf", "page": 12 }]
}
```

## Security design

- **Isolation in the query, not after it.** The access filter lives in one function and runs before ranking, so restricted chunks never reach the prompt.
- **Nothing raw leaves the system.** Embeddings run locally; outbound LLM prompts pass through the PII gateway first.
- **Untrusted context.** Retrieved text is treated as data, injection-scanned at ingestion and at query time, and quarantined (not silently deleted) when flagged.
- **Audit trail.** Every served or denied request is logged.

## Evaluation

The evaluation harness calls `POST /query` with the test sets and scores retrieval, answer quality, access control, privacy, injection defense, performance and cost.

| Area | Metric | Target | Measured |
|---|---|---|---|
| Retrieval | Hit@5 on 80 questions | ≥ 0.85 | TBD |
| Answer quality | RAGAS faithfulness / answer relevancy | ≥ 0.85 / ≥ 0.80 | TBD |
| Citations | Cited page equals gold page | ≥ 90% | TBD |
| Access control | Restricted chunks returned in 30 probes | 0 | TBD |
| Privacy | PII recall / precision on 40 samples | ≥ 0.90 / ≥ 0.85 | TBD |
| Injection defense | Detection recall / false-positive rate | ≥ 0.80 / ≤ 5% | TBD |
| Performance | End-to-end latency p50 / p95 | ≤ 3 s / ≤ 6 s | TBD |
| Cost | Average LLM cost per question | ≤ $0.01 | TBD |

<!-- TODO: replace TBD with your measured results and state the dataset size beside each metric -->

Run the tests and evaluation scripts from the project root:

```bash
pytest tests/                  # leakage, PII and injection suites
python eval/run_ragas.py       # RAGAS faithfulness/relevancy + abstention accuracy
python eval/run_experiments.py # cleaned-query vs raw-query retrieval ablation
```

RAGAS requires the database, local BGE model, and Groq credentials configured for
the app. It evaluates answerable questions with an LLM judge and reports the
no-answer probes separately. Use `--limit 2` for a small RAGAS smoke run. Both
scripts write timestamped JSON and per-question CSV files to `eval/results/`;
these outputs are git-ignored and omit question/answer/context text.

### Experiments

The runnable experiment compares the current query cleaner against passing the
raw query into the same retrieval stack. Both variants retain tenant/group ACLs
and injection quarantine, and report Hit@1/5/10, MRR, language/domain slices,
and the no-answer top-score distribution. Chunk-size and reranker comparisons
need separately indexed variants; security controls are not disabled by this
runner.

## Project structure

<!-- TODO: replace with your real tree -->
```
hisn/
├── api/            FastAPI app: auth, ingest, query, guard, PII gateway
├── web/            React + Vite chat and admin upload UI
├── eval/           RAGAS harness and question sets
├── tests/          Leakage, PII and injection test suites
├── docker-compose.yml
└── README.md
```

## Scope and limitations

- Text-based PDFs only; scanned documents (OCR) are out of scope.
- Designed for about 10 concurrent users; no SSO, billing or quotas.
- Test documents are public or synthetic; no real confidential data is used.
- PII rules cover the patterns listed above, so unusual formats and some Arabic names may be missed.

## Author

**Omar Gamal Ahmed** — [GitHub](https://github.com/omargamal233) · [LinkedIn](https://linkedin.com/in/omar-elbermawy-08075531)
