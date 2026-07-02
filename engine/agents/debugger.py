"""Step 2b — Auto-debug agent. Reads a failed build log and returns fixed files."""
from .. import llm

DEBUG_SYSTEM = """You are the build-fixer for FalconForge. A Vite/TypeScript build
FAILED. You are given the error log and the current source files. Return corrected
files so the build passes.

Constraints (same as the coder):
- Only react + react-dom are installed. Remove/replace any other imports.
- Fix the SPECIFIC errors in the log (missing imports, syntax, type issues, wrong
  paths). Do not rewrite the app; make the smallest changes that compile.
- Return COMPLETE file contents for every file you touch.

OUTPUT STRICT JSON: { "files": [ { "path": "...", "content": "..." } ] }
Explain nothing. Return ONLY the JSON object."""


def fix(error_log: str, current_source: dict) -> list:
    blob = "\n\n".join(f"--- {p} ---\n{c}" for p, c in current_source.items())
    # keep the log bounded so we stay under token limits
    log = error_log[-4000:]
    messages = [
        {"role": "system", "content": DEBUG_SYSTEM},
        {
            "role": "user",
            "content": f"BUILD ERROR LOG:\n{log}\n\nCURRENT SOURCE:\n{blob}",
        },
    ]
    data = llm.chat_json(messages, temperature=0.2)
    files = data.get("files") or []
    return [f for f in files if isinstance(f, dict) and f.get("path") and "content" in f]
