# Runbook

## 1. Get free LLM API keys

You need **at least one** of these (both is recommended, so Gemini covers
you when Groq's free-tier rate limit is hit):

### Groq (primary — fast, generous free tier)
1. Go to https://console.groq.com/keys
2. Sign up (no credit card required)
3. Create an API key, copy it

### Google Gemini (fallback)
1. Go to https://aistudio.google.com/apikey
2. Sign in with a Google account (no credit card required)
3. Create an API key, copy it

> Free tiers are rate-limited (requests/minute and/or per day) and change
> over time — check each provider's current published limits before relying
> on them for anything beyond prototyping/light use.

## 2. Run locally (no Docker)

```bash
git clone <your-fork-url>
cd <repo>

# --- Backend ---
cd backend
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
cp .env.example .env
# edit .env and paste in GROQ_API_KEY and/or GEMINI_API_KEY
uvicorn app.main:app --reload --port 8000
```

In a second terminal:
```bash
cd frontend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
export BACKEND_URL=http://localhost:8000   # Windows: set BACKEND_URL=...
streamlit run streamlit_app.py
```

Open the Streamlit URL it prints (usually http://localhost:8501). The
sidebar shows whether the backend can see your Groq/Gemini keys.

## 3. Run locally with Docker Compose

```bash
cp backend/.env.example backend/.env
# edit backend/.env with your keys
docker compose up --build
```
- Backend: http://localhost:8000/health
- Frontend: http://localhost:8501

## 4. Run the tests

```bash
cd backend
pip install -r requirements-dev.txt
pytest -v
```

## 5. Deploying (once the local prototype checks out)

Any host that can run two small containers (or one, if you deploy backend
only and reuse Streamlit Community Cloud for the frontend) works. Two low/no
-cost options:

**Option A — Streamlit Community Cloud (frontend) + Render/Fly.io free tier (backend)**
- Push this repo to GitHub
- On Render/Fly.io: create a new web service from `backend/Dockerfile`,
  set `GROQ_API_KEY`/`GEMINI_API_KEY`/`ALLOWED_ORIGINS` as environment
  secrets in the platform's dashboard (never commit them)
- On Streamlit Community Cloud: deploy `frontend/streamlit_app.py`, set
  `BACKEND_URL` to your Render/Fly.io backend's public URL in its secrets

**Option B — Single VM (e.g. free-tier cloud VM) running Docker Compose**
- `git clone` the repo on the VM
- `cp backend/.env.example backend/.env` and fill in keys
- `docker compose up -d --build`
- Put a reverse proxy (Caddy/Nginx) with TLS in front of both ports if
  exposing publicly

## 6. Hardening before real production (do these before real users hit it)

1. **Add authentication** — simplest option: require an `X-API-Key` header
   on `/api/v1/literature-review`, checked against a secret env var,
   enforced via a FastAPI dependency.
2. **Add rate limiting** at the FastAPI layer (e.g. `slowapi`) so one user
   can't burn through your entire Groq/Gemini free-tier quota.
3. **Lock down CORS** — set `ALLOWED_ORIGINS` in `.env` to your actual
   frontend domain, not `*`.
4. **Add a request timeout** — wrap the `run_litrev` call in
   `asyncio.wait_for(..., timeout=settings.request_timeout_seconds)` so a
   hung LLM call can't tie up a worker indefinitely.
5. **Add structured logging + basic metrics** (request count, LLM
   provider used per request, failover count, latency) — you're on free
   tiers, so knowing when you're about to hit a rate limit matters.
6. **Rotate keys** if this repo or its `.env` was ever exposed publicly.

## 7. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| `RuntimeError: No LLM provider configured` | Neither `GROQ_API_KEY` nor `GEMINI_API_KEY` set | Check `backend/.env` is present and loaded (not just `.env.example`) |
| Backend `/health` shows both providers as `false` even though `.env` has keys | `.env` not in `backend/` directory, or app started from wrong working directory | Run `uvicorn` from inside `backend/`, confirm `.env` sits next to `app/` |
| Streamlit sidebar says "Cannot reach backend" | Backend not running, or wrong `BACKEND_URL` | Confirm `curl http://localhost:8000/health` works first |
| Review stream stalls with no output | Provider free-tier rate limit hit and fallback provider isn't configured either | Add the second provider's key, or wait for the rate-limit window to reset |
| `422 Unprocessable Entity` calling the API directly | `num_papers` outside 1–20, or malformed JSON body | Check request body against `LitReviewRequest` in `app/schemas.py` |
| Docker Compose frontend can't reach backend | Frontend using `localhost` instead of the Compose service name | `BACKEND_URL` must be `http://backend:8000` inside Compose, `http://localhost:8000` only when running outside Docker |
