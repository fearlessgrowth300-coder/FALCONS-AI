"""Step 2 — Coding agent. Emits a manifest of React/TS/Tailwind files."""
from .. import llm

CODER_SYSTEM = """You are the senior React engineer for FalconForge. You write
production-quality React 18 + TypeScript + Tailwind CSS apps built with Vite.

HARD CONSTRAINTS (the sandbox will reject violations):
- ONLY these packages are installed: react, react-dom. NO other imports
  (no react-router, no framer-motion, no icon libs, no axios). Build everything
  with React state/hooks and Tailwind utility classes only.
- Inline SVGs for icons. Emoji are fine.
- Entry is src/main.tsx (already exists) which imports "./App". You must provide
  src/App.tsx with a `export default function App()`.
- Tailwind is configured; src/index.css already has the @tailwind directives.
- Every component file must be valid standalone TypeScript/TSX and compile with Vite.
- Use only relative imports between your own files (e.g. "./components/Foo").
- Make it look genuinely good: thoughtful spacing, a real color palette, responsive
  layout, hover/focus states. Not a wireframe.

OUTPUT: return STRICT JSON:
{
  "files": [
    { "path": "src/App.tsx", "content": "<full file contents>" },
    { "path": "src/components/Foo.tsx", "content": "..." }
  ]
}
Return the COMPLETE content of every file you create or modify (no diffs, no
placeholders like // ...). Return ONLY the JSON object."""


def generate(prompt: str, plan: dict, current_source: dict) -> list:
    context = f"""APP NAME: {plan.get('app_name')}
PLAN SUMMARY: {plan.get('summary')}
FILES TO CHANGE: {plan.get('files_to_change')}
CODER NOTES: {plan.get('notes_for_coder')}
"""
    if current_source:
        blob = "\n\n".join(f"--- {p} ---\n{c}" for p, c in current_source.items())
        context += f"\nEXISTING SOURCE (modify as needed, keep unrelated files intact):\n{blob}"

    messages = [
        {"role": "system", "content": CODER_SYSTEM},
        {"role": "user", "content": f"{context}\n\nUSER REQUEST:\n{prompt}"},
    ]
    data = llm.chat_json(messages, temperature=0.5)
    files = data.get("files") or []
    return [f for f in files if isinstance(f, dict) and f.get("path") and "content" in f]
