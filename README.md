# Hisn (حصن)
Secure bilingual knowledge assistant: access-aware RAG, PII redaction, prompt-injection defense.

## Quick start
1. Copy `.env.example` to `.env` and set the values.
2. `docker compose up -d`
3. Create a virtualenv and `pip install -r requirements.txt`
4. Put PDFs in `data/raw/` and list them in `data/manifest.csv`
5. Run `python -m scripts.ingest` to load the listed PDFs into PostgreSQL.

## Layout
- `app/` application code, one file per concept
- `scripts/` seed, ingest, command-line ask
- `data/` raw PDFs, synthetic files, evaluation sets, manifest
- `tests/` access, PII and injection tests
- `eval/` RAGAS and experiments
- `web/` simple UI (last)
- `docs/` notes and diagrams
