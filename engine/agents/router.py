"""Step 1 — Router/Planner agent.

Looks at the user's prompt + the project's current source files and produces a
structured plan: what to change, whether a database is implied, and a name.
"""
from .. import llm

ROUTER_SYSTEM = """You are the Router/Planner for FalconForge, an AI app builder that
generates React + TypeScript + Tailwind (Vite) web apps.

You are given the user's request and the CURRENT source files of their project
(may be empty for a brand-new app). Decide the concrete plan of attack.

Return STRICT JSON with this shape:
{
  "app_name": "kebab-case-short-name",
  "summary": "one sentence describing what will be built or changed",
  "is_new_app": true/false,
  "files_to_change": ["src/App.tsx", "src/components/TodoList.tsx"],
  "needs_database": true/false,
  "database_reason": "why data storage is or isn't needed",
  "notes_for_coder": "specific, actionable guidance: components, state, layout, features"
}

Rules:
- Only ever plan changes under src/. Never touch config files.
- needs_database is true ONLY if the app must persist data across reloads/users
  (saving tasks, accounts, posts). Pure UI/visual apps => false.
- Keep files_to_change minimal and precise.
Return ONLY the JSON object."""


def plan(prompt: str, current_source: dict) -> dict:
    if current_source:
        files_blob = "\n\n".join(
            f"--- {path} ---\n{content}" for path, content in current_source.items()
        )
        state = f"CURRENT PROJECT FILES:\n{files_blob}"
    else:
        state = "CURRENT PROJECT FILES: (none — this is a brand-new app)"

    messages = [
        {"role": "system", "content": ROUTER_SYSTEM},
        {"role": "user", "content": f"{state}\n\nUSER REQUEST:\n{prompt}"},
    ]
    data = llm.chat_json(messages, max_tokens=1200, temperature=0.2)

    # normalize / defensive defaults
    data.setdefault("app_name", "forge-app")
    data.setdefault("summary", prompt[:120])
    data.setdefault("is_new_app", not bool(current_source))
    data.setdefault("files_to_change", ["src/App.tsx"])
    data.setdefault("needs_database", False)
    data.setdefault("notes_for_coder", prompt)
    return data
