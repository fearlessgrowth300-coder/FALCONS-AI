# FalconForge Engine (Python)

A Lovable-style pipeline: **plain-English prompt → real React/Vite/Tailwind app → built → committed → (optionally) deployed.**

## Pipeline (prompt → production)

1. **Router** (`agents/router.py`) — reads your prompt + current project files, plans the change.
2. **Codegen + Sandbox** (`agents/coder.py`, `sandbox.py`) — writes React/TS/Tailwind files into an isolated workspace and runs a **real `npm run build`**.
3. **Auto-debug** (`agents/debugger.py`) — on a build failure, feeds the error back to the model and re-builds (loops up to `MAX_DEBUG_ITERATIONS`).
4. **Database** (`agents/database.py`) — if the app needs persistence, designs a Supabase/Postgres schema + RLS (applies it when keys are set, else writes `supabase/schema.sql`).
5. **Git** (`vcs.py`) — commits every successful generation (each prompt = a checkpoint).
6. **Deploy** (`deploy.py`) — optionally publishes `dist/` to Vercel's CDN and returns a live URL.

## Architecture notes

- **Shared template** (`template/`) has `node_modules` installed **once**. Each project workspace junctions to it, so builds take ~2s with no per-project `npm install`.
- The LLM only writes app files (`src/*`); all boilerplate comes from the template → stays within token limits.
- The LLM client (`llm.py`) is **OpenAI-compatible** — works with OpenAI, OpenRouter, Groq, Together, Cerebras, or local Ollama by changing env vars only.

## Setup

```bash
# from the falconforge/ directory
python -m venv engine/.venv
engine/.venv/Scripts/python -m pip install -r engine/requirements.txt
```

Set your provider in `falconforge/.env.local`:

```
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
LLM_API_KEY=sk-...        # <-- paste your key here
```

(If `LLM_API_KEY` is empty, the engine falls back to the legacy `GROQ_*` vars.)

## Run

```bash
# from the falconforge/ directory
engine/.venv/Scripts/python -m uvicorn engine.main:app --reload --port 8000
```

Open http://127.0.0.1:8000 — type a prompt, watch the pipeline stream, preview the built app.

## API

- `POST /api/generate` `{prompt, project_id?, deploy?}` → NDJSON event stream
- `GET /preview/{project_id}/index.html` → the built app
- `GET /api/history/{project_id}` → git commit history
- `GET /api/health` → provider/config status
