# Hisn web client

This Next.js app provides the Hisn sign-in, question-and-answer, and PDF upload screens. It calls the FastAPI backend through same-origin `/api/hisn/*` routes, which Next.js forwards to `HISN_API_URL`.

## Run locally

Start the backend from the repository root in one terminal:

```powershell
docker compose up -d
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

The backend must have a configured `.env`, initialized database, and seeded account. See the [project README](../README.md) for backend setup.

Start the frontend from the repository root in another terminal:

```powershell
cd web
pnpm install
Copy-Item .env.example .env.local
pnpm dev
```

Open [http://localhost:3000](http://localhost:3000). The default settings point to the local API at `http://127.0.0.1:8000` and use the live backend. Change `HISN_API_URL` in `.env.local` if the backend runs elsewhere.

Sample UI data is opt-in. Set `NEXT_PUBLIC_HISN_SAMPLE_MODE=true` in `.env.local` only to preview the interface without the backend, then restart the Next.js server.
