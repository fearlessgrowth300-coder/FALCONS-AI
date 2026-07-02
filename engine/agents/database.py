"""Step 3 — Automated backend. Generates Postgres schema + RLS for Supabase.

If SUPABASE_URL + SUPABASE_SERVICE_KEY are configured we attempt to apply the SQL
via the Supabase SQL endpoint; otherwise we still write supabase/schema.sql into the
project so it's ready to run. Fully graceful either way.
"""
import httpx
from .. import llm, config

DB_SYSTEM = """You are the database architect for FalconForge apps backed by Supabase
(Postgres). Given an app description, design a MINIMAL schema.

Return STRICT JSON:
{
  "tables": ["todos"],
  "sql": "create table if not exists todos (...); alter table todos enable row level security; create policy ...;",
  "summary": "one sentence describing the schema"
}

Rules:
- Use `create table if not exists`.
- Enable Row-Level Security on every table and add sensible policies
  (e.g. allow anon read/insert for a demo, or auth.uid()-scoped if user-owned).
- Use uuid primary keys with default gen_random_uuid() and a created_at timestamptz default now().
Return ONLY the JSON object."""


def design(prompt: str, plan: dict) -> dict:
    messages = [
        {"role": "system", "content": DB_SYSTEM},
        {
            "role": "user",
            "content": f"APP: {plan.get('summary')}\nDETAILS: {plan.get('notes_for_coder')}\n\nREQUEST: {prompt}",
        },
    ]
    data = llm.chat_json(messages, max_tokens=1500, temperature=0.2)
    data.setdefault("tables", [])
    data.setdefault("sql", "")
    data.setdefault("summary", "No schema generated.")
    return data


def apply(sql: str) -> dict:
    """Attempt to run the DDL against Supabase. Returns {applied, detail}."""
    if not (config.SUPABASE_URL and config.SUPABASE_SERVICE_KEY):
        return {"applied": False, "detail": "No Supabase keys set — schema.sql written to project for manual apply."}
    # Supabase exposes SQL via the pg-meta/query endpoint used by the dashboard.
    url = config.SUPABASE_URL.rstrip("/") + "/pg/query"
    try:
        resp = httpx.post(
            url,
            headers={
                "Authorization": f"Bearer {config.SUPABASE_SERVICE_KEY}",
                "apikey": config.SUPABASE_SERVICE_KEY,
                "Content-Type": "application/json",
            },
            json={"query": sql},
            timeout=30.0,
        )
        if resp.status_code < 300:
            return {"applied": True, "detail": "Schema applied to Supabase."}
        return {"applied": False, "detail": f"Supabase returned {resp.status_code}: {resp.text[:200]}"}
    except httpx.HTTPError as e:
        return {"applied": False, "detail": f"Could not reach Supabase: {e}"}
