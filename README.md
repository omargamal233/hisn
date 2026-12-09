# Hisn (حصن)

Hisn is a bilingual Arabic/English document assistant with a FastAPI backend and Next.js web client. It indexes PDF documents, retrieves relevant text by tenant and document group, detects prompt-injection text, redacts PII before sending prompts to the LLM, and returns answers with page-level citations.

The web client provides sign-in, document upload, and question-and-answer screens. It connects to FastAPI through a same-origin Next.js proxy. This repository does not include a Langfuse deployment.

## Implemented features

- **Bilingual PDF ingestion:** extracts text page by page with PyMuPDF, cleans the text, detects Arabic or English, and creates text chunks.
- **Local embeddings:** uses a configured BGE-M3 Sentence Transformers model and PostgreSQL pgvector cosine search.
- **Tenant and group access control:** JWT-authenticated users receive the tenant and group memberships loaded from PostgreSQL.
- **ACL-filtered retrieval:** the retrieval SQL applies tenant and group filters and excludes quarantined chunks before ranking.
- **Cited answers:** the LLM response is validated with Pydantic and citations link to the retrieved chunk, document, filename, and PDF page.
- **No-answer handling:** the assistant refuses when no safe chunks are retrieved or the model reports insufficient evidence.
- **PII redaction:** emails, validated Egyptian national IDs and mobile numbers, contextual English/Arabic names, and optional Presidio entities are replaced with placeholders before the prompt reaches the LLM.
- **Prompt-injection screening:** deterministic Arabic/English rules filter suspicious questions and chunks before generation and ingestion.
- **Audit records:** database records track uploads and queries. Raw questions are not stored in the query audit path.
- **Evaluation tooling:** pytest suites cover access filtering, PII, injection guards, and retrieval; scripts provide RAGAS and cleaned-versus-raw retrieval experiments.
- **Web client:** Next.js and React provide login, scoped document-group upload, and cited question-answering screens.

## Data scope

The example manifest contains:

- Egyptian Labor Law 14/2025 in Arabic and English
- Egyptian Cybercrime Law 175/2018 in Arabic and English
- Egyptian consumer protection material in Arabic and English
- Synthetic management compensation PDFs for the management group

The source PDFs under `data/raw/` are ignored by Git. Evaluation and synthetic PDFs live under `data/eval/` and `data/synthetic/`.

## Architecture

```text
PDF ingestion
PyMuPDF -> text cleaning -> page chunks -> injection scan -> BGE-M3 -> pgvector

Question flow
JWT login -> tenant/group lookup -> query injection check -> ACL-filtered retrieval
-> PII redaction -> Groq LLM -> Pydantic validation -> citation response

Web client
Browser -> Next.js UI and same-origin API proxy -> FastAPI
```

The database schema is initialized by `app/db.py`. It stores tenants, groups, users, memberships, documents, page chunks, pgvector embeddings, quarantine flags, and audit entries.

## API

FastAPI exposes these routes:

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/login` | OAuth2 password login; returns a JWT bearer token |
| `POST` | `/query` | Answer a question within the authenticated tenant and groups |
| `GET` | `/groups` | List document groups available to the authenticated user |
| `POST` | `/upload` | Upload a PDF of up to 20 MB and 300 pages into an accessible group |

Interactive documentation is available at `/docs` after the API starts.

Example login:

```bash
curl -X POST "http://127.0.0.1:8000/login" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -d "username=alice&password=YOUR_PASSWORD"
```

Example query:

```bash
curl -X POST "http://127.0.0.1:8000/query" \
  -H "Authorization: Bearer YOUR_ACCESS_TOKEN" \
  -H "Content-Type: application/json" \
  -d "{\"question\":\"What are the rules for wages?\",\"k\":5}"
```

Example response:

```json
{
  "found": true,
  "answer": "Wages must be paid according to the period applicable to the employment arrangement.",
  "citations": [
    {
      "chunk_id": 123,
      "title": "Labor Law 14/2025 (EN)",
      "filename": "labor_14_2025_en.pdf",
      "page": 44
    }
  ]
}
```

The actual response is determined by the indexed documents and retrieved evidence.

## Technology

| Area | Technology |
|---|---|
| Web client | Next.js, React, TypeScript, Tailwind CSS |
| API | Python, FastAPI, Pydantic, Uvicorn |
| Authentication | JWT (HS256), bcrypt |
| Database | PostgreSQL 16, pgvector, psycopg |
| PDF parsing | PyMuPDF |
| Embeddings | BGE-M3 through Sentence Transformers |
| Generation | Groq through `langchain-groq` |
| Privacy | Microsoft Presidio plus Arabic/Egyptian and contextual regex rules |
| Evaluation | pytest and RAGAS |
| Local infrastructure | Docker Compose |

## Getting started

### Prerequisites

- Python 3.11 or 3.12
- Docker with Docker Compose
- Node.js and pnpm (for the web client; see `web/package.json` for the pnpm version)
- A Groq API key
- A local BGE-M3 model directory

### 1. Create the environment

```bash
git clone https://github.com/omargamal233/hisn.git
cd hisn

python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```

### 2. Configure PostgreSQL and the model

Start PostgreSQL and Adminer:

```bash
docker compose up -d
```

Copy `.env.example` to `.env`, then set private values and your local model path:

```env
POSTGRES_USER=hisn
POSTGRES_PASSWORD=replace_with_a_private_password
POSTGRES_DB=hisn
DATABASE_URL=postgresql://hisn:replace_with_a_private_password@localhost:5432/hisn

EMBEDDING_MODEL_PATH=D:/path/to/your/BGE-M3/model

JWT_SECRET=replace_with_a_random_string_of_at_least_32_bytes
GROQ_API_KEY=replace_with_your_groq_api_key
LLM_MODEL=openai/gpt-oss-20b
```

Do not reuse the placeholder passwords or JWT secret.

### 3. Initialize and seed the database

Initialize the schema:

```bash
python -m app.db
```

Set a password for the seed accounts, then create the development tenants and groups:

```powershell
$env:HISN_SEED_PASSWORD = "replace_with_a_password_of_at_least_12_bytes"
python scripts/seed.py
```

The seed script creates tenants `A` and `B`, their configured groups, and accounts `admin_a`, `alice`, `amr`, `bassem`, and `bayan`. It intentionally does not create default passwords.

For different passwords per account, use variables such as `HISN_SEED_PASSWORD_ADMIN_A`.

### 4. Ingest the example documents

Place the PDF files referenced by `data/manifest.csv` in their matching `data/raw/` or `data/synthetic/` paths, then run:

```bash
python scripts/ingest.py
```

Documents may also be uploaded through `POST /upload` after authentication.

### 5. Start the API

```bash
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

Open `http://127.0.0.1:8000/docs` for the Swagger UI.

### 6. Start the web client

In a second terminal, from the repository root:

```powershell
cd web
pnpm install
Copy-Item .env.example .env.local
pnpm dev
```

Open `http://localhost:3000`. The client uses the live API at `http://127.0.0.1:8000` by default. Update `web/.env.local` if the API runs at a different address. Sample UI mode is off by default; set `NEXT_PUBLIC_HISN_SAMPLE_MODE=true` only to preview the UI with mock data.

## Command-line question tool

```bash
python scripts/ask.py "What are the wage payment deadlines?" --tenant 1 --groups 1 --no-llm
python scripts/ask.py "What are the wage payment deadlines?" --tenant 1 --groups 1
```

Use `--qfile`, `-k`, and `--out` for file input and saved output.

## Testing and evaluation

Run the unit and security regression suites:

```bash
pytest tests/
```

The test suites include:

- `tests/test_retrieval.py`
- `tests/test_leakage.py`
- `tests/test_pii.py`
- `tests/test_injection.py`

Run a RAGAS evaluation after database setup and document ingestion:

```bash
python eval/run_ragas.py --limit 2
python eval/run_ragas.py
```

RAGAS requires `GROQ_API_KEY`, `RAGAS_MODEL` optionally, the local embedding model, and the populated database. Its output is written under `eval/results/`.

Run the safe retrieval ablation:

```bash
python eval/run_experiments.py --variants both --limit 40
```

This compares the production text cleaner with raw query text while retaining the tenant, group, and quarantine filters.

Evaluation data includes 40 retrieval questions, 42 RAGAS questions, 30 access-control probes, 20 PII cases, and 25 injection cases. These files are labeled datasets, not claims of final benchmark scores. Reported metrics should be recorded only after running the relevant evaluation against the indexed project documents.

## Security behavior

- Retrieval is filtered by tenant and group in SQL before ranking.
- Administrators receive the groups in their tenant; other users receive only their database memberships.
- Quarantined chunks are excluded from retrieval and from the LLM prompt.
- Suspicious questions are rejected, and suspicious retrieved text is filtered.
- PII is redacted before generation and placeholders are restored only in the returned answer.
- Audit entries do not include the raw question in the `/query` path.
- Uploaded PDFs are limited to 20 MB and 300 extracted pages.

## Project structure

```text
app/
  auth.py       JWT login and database-backed membership
  chunker.py    Page-text chunking
  db.py         PostgreSQL schema and connections
  embedder.py   Local BGE-M3 embeddings
  guard.py      Arabic/English prompt-injection rules
  llm.py        Groq prompting and Pydantic answer parsing
  main.py       FastAPI routes
  parser.py     PyMuPDF PDF parsing
  pii.py        PII detection and restoration
  retrieval.py  ACL-filtered pgvector search
web/
  app/          Next.js routes and page layouts
  components/   Hisn screens and shared UI
  lib/          API client and utilities
  package.json  Web dependencies and scripts
data/
  raw/          Source PDFs, ignored by Git
  synthetic/    Synthetic evaluation documents
  eval/         Retrieval, PII, injection, and access datasets
eval/
  run_ragas.py
  run_experiments.py
scripts/
  seed.py       Create tenants, groups, and seed accounts
  ingest.py     Index the manifest PDFs
  ask.py        Command-line question tool
tests/
  test_*.py
web/README.md
docker-compose.yml
requirements.txt
```

## Limitations

- The ingestion and upload paths work with extractable PDF text; they do not implement OCR.
- PII detection is rule-based plus optional Presidio analysis and will not detect every format or name.
- Prompt-injection protection uses deterministic patterns, not an LLM judge.
- The web client requires the FastAPI backend for sign-in, uploads, and live answers; sample mode is only a UI preview.
- Docker Compose starts PostgreSQL and Adminer only.
- Pydantic validates the LLM JSON structure, but the factual quality still depends on retrieval and the source documents.

## Author

**Omar Gamal Ahmed**  
[GitHub](https://github.com/omargamal233) · [LinkedIn](https://linkedin.com/in/omar-elbermawy-08075531)
