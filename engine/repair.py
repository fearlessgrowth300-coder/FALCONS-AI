"""The repair loop.

When a check fails, the error is handed to a SURGICAL repair agent:

    The build failed.
    Error: <paste>
    Task: Fix the root cause. Do not rewrite the whole app unless necessary.
    After fixing, run: npm run lint, npm run build. Stop only when both pass.

The agent edits ONLY the file(s) implicated by the error and returns their full
contents — it does not touch the rest of the app. The loop runs lint AND build,
feeding back whichever fails, and stops only when both pass.
"""
import re
from pathlib import Path

from . import llm
from .controller import build_and_repair

# Checks that must BOTH pass for the loop to stop.
LINT_AND_BUILD = ["npm run lint", "npm run build"]

# Match app/components/... paths with either / or \ separators (Windows build/lint
# logs use backslashes), then normalize to forward slashes.
_FILE_RE = re.compile(r"((?:app|components|lib|src|pages)[\\/][\w./\\\-]+\.(?:tsx?|jsx?|css))")

REPAIR_SYSTEM = """You are the repair agent for a Next.js + Tailwind website builder.
A check (lint or build) FAILED. You are given the error and ONLY the file(s) the
error points at.

Task:
- Fix the ROOT CAUSE of the error.
- Do NOT rewrite the whole app. Make the SMALLEST change that fixes it.
- Only next + react + tailwind are available — no other packages.
- Preserve everything unrelated to the error.

Return STRICT JSON: { "files": [ { "path": "<relative path>", "content": "<FULL fixed file>" } ] }
Return only the file(s) you actually changed. Return ONLY the JSON object."""


def implicated_files(error_log: str) -> list:
    """Extract the file paths the error refers to (deduped, in order)."""
    seen, out = set(), []
    for m in _FILE_RE.finditer(error_log or ""):
        rel = m.group(1).replace("\\", "/")
        if rel not in seen:
            seen.add(rel)
            out.append(rel)
    return out


def _read(project_path: Path, rels: list) -> dict:
    files = {}
    for rel in rels:
        p = project_path / rel
        if p.is_file():
            files[rel] = p.read_text(encoding="utf-8", errors="replace")
    return files


def _fallback_files(project_path: Path) -> dict:
    """When the error names no file, send a bounded default context."""
    rels = []
    for base in ("app/page.tsx", "app/layout.tsx"):
        if (project_path / base).is_file():
            rels.append(base)
    comp = project_path / "components"
    if comp.is_dir():
        for p in sorted(comp.glob("*.tsx"))[:6]:
            rels.append(str(p.relative_to(project_path)).replace("\\", "/"))
    return _read(project_path, rels)


def _write_only(project_path: Path, files) -> list:
    written = []
    for f in files or []:
        rel = str(f.get("path", "")).strip().lstrip("/\\")
        if not rel or ".." in Path(rel).parts:
            continue
        dst = project_path / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(f.get("content", ""), encoding="utf-8")
        written.append(rel)
    return written


def surgical_repair(task, project_path, error_log):
    """Minimal, root-cause repair agent. Signature matches the controller's agent
    contract (task, project_path, error_log). No-ops when there's no error yet."""
    if not error_log:
        return []  # attempt 1 (no failure) — leave the app alone
    project_path = Path(project_path)

    rels = implicated_files(error_log)
    context = _read(project_path, rels) if rels else {}
    if not context:
        context = _fallback_files(project_path)

    blob = "\n\n".join(f"--- {p} ---\n{c}" for p, c in context.items()) or "(no files found)"
    user = (
        "The build failed.\n\nError:\n" + error_log[-4000:] +
        "\n\nOnly these files are provided — change as few as possible:\n" + blob
    )
    data = llm.chat_json(
        [{"role": "system", "content": REPAIR_SYSTEM}, {"role": "user", "content": user}],
        temperature=0.1,
    )
    return _write_only(project_path, data.get("files", []))


def repair_loop(project_path, agent=surgical_repair, checks=None,
                max_attempts: int = 6, on_event=None) -> dict:
    """Run lint + build, repairing on failure, until BOTH pass (or give up)."""
    return build_and_repair(
        project_path,
        task="Fix the root cause of the failing check without rewriting the whole app.",
        agent=agent,
        checks=checks or LINT_AND_BUILD,
        max_attempts=max_attempts,
        on_event=on_event,
    )
