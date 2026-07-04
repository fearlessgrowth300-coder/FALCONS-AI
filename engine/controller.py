"""Self-healing build controller.

The loop your customers never see: a coding agent edits the project, then real
shell checks (install / lint / build) run. Any failure is fed back to the agent
as an error log, and it tries again — up to MAX_ATTEMPTS — until the build is
green. This is the production version of the classic skeleton (call_agent no
longer just prints a prompt; it edits files via the model).

The agent is pluggable (`agent=` param) so it can be backed by the model API,
Claude Code, Codex, or a deterministic fixer in tests.
"""
import json
import subprocess
from pathlib import Path

from . import llm

MAX_ATTEMPTS = 6
DEFAULT_CHECKS = ["npm install", "npm run lint", "npm run build"]


# --------------------------------------------------------------------------- #
# Shell + project helpers
# --------------------------------------------------------------------------- #
def run(command: str, cwd, timeout: int = 600):
    """Run a shell command. Returns (ok, stdout, stderr)."""
    try:
        result = subprocess.run(
            command,
            cwd=str(cwd),
            shell=True,
            text=True,
            capture_output=True,
            timeout=timeout,
        )
        return result.returncode == 0, result.stdout or "", result.stderr or ""
    except subprocess.TimeoutExpired as e:
        return False, (e.stdout or ""), f"Command timed out after {timeout}s."


def _npm_scripts(project_path: Path) -> set:
    try:
        pkg = json.loads((project_path / "package.json").read_text(encoding="utf-8"))
        return set((pkg.get("scripts") or {}).keys())
    except Exception:  # noqa: BLE001
        return set()


def _should_skip(command: str, scripts: set) -> bool:
    """Skip `npm run <x>` when the project has no such script (e.g. no lint)."""
    parts = command.split()
    if len(parts) >= 3 and parts[0] == "npm" and parts[1] == "run":
        return parts[2] not in scripts
    return False


def _read_source(project_path: Path, limit_bytes: int = 24000) -> dict:
    """Collect src/* files so the agent can reason about the current code."""
    out, total = {}, 0
    src = project_path / "src"
    if not src.is_dir():
        return out
    for p in sorted(src.rglob("*")):
        if p.is_file() and p.suffix in (".tsx", ".ts", ".jsx", ".js", ".css"):
            text = p.read_text(encoding="utf-8", errors="replace")
            total += len(text)
            if total > limit_bytes:
                break
            out[str(p.relative_to(project_path)).replace("\\", "/")] = text
    return out


def _write_files(project_path: Path, files) -> list:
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


def _first_error(log: str) -> str:
    for line in log.splitlines():
        low = line.lower()
        if "error" in low or "failed" in low or "not found" in low or "cannot" in low:
            return line.strip()[:200]
    lines = [l for l in log.strip().splitlines() if l.strip()]
    return (lines[-1][:200] if lines else "build failed")


# --------------------------------------------------------------------------- #
# The coding agent (real model, via the OpenAI-compatible llm client)
# --------------------------------------------------------------------------- #
AGENT_SYSTEM = """You are the coding agent for an AI website builder that generates
React + TypeScript + Tailwind (Vite) apps.

You are given a task, the current source files, and (maybe) the log of a failed
build. Edit the code to accomplish the task AND make the build pass.

Rules:
- Fix the ROOT CAUSE, not the symptom. Do not only explain.
- Only react + react-dom are installed — no other npm packages.
- Return COMPLETE file contents for every file you create or change (no diffs,
  no "// ..." placeholders).
- Keep it production-quality.

Return STRICT JSON:
{ "files": [ { "path": "src/App.tsx", "content": "<full file>" } ], "note": "<one line>" }
Return ONLY the JSON object."""


def llm_agent(task: str, project_path, error_log=None) -> list:
    """Default agent: asks the model for file edits and writes them to disk."""
    project_path = Path(project_path)
    source = _read_source(project_path)
    src_blob = "\n\n".join(f"--- {p} ---\n{c}" for p, c in source.items()) or "(no source yet)"
    user = (
        f"TASK:\n{task}\n\n"
        f"CURRENT SOURCE:\n{src_blob}\n\n"
        f"PREVIOUS ERROR:\n{error_log or 'No previous error.'}"
    )
    data = llm.chat_json(
        [{"role": "system", "content": AGENT_SYSTEM}, {"role": "user", "content": user}]
    )
    return _write_files(project_path, data.get("files", []))


# --------------------------------------------------------------------------- #
# The controller loop
# --------------------------------------------------------------------------- #
def build_and_repair(
    project_path,
    task: str,
    agent=llm_agent,
    checks=None,
    max_attempts: int = MAX_ATTEMPTS,
    on_event=None,
) -> dict:
    """Edit → check → repair until green (or give up). Returns a result dict.

    on_event(dict) receives friendly progress events (attempt/agent/check/success).
    """
    project_path = Path(project_path)
    checks = checks or DEFAULT_CHECKS
    error_log = None

    def emit(**e):
        if on_event:
            on_event(e)

    for attempt in range(1, max_attempts + 1):
        emit(type="attempt", attempt=attempt, max=max_attempts)

        # 1) Let the agent write/fix the code.
        try:
            changed = agent(task, project_path, error_log)
            emit(type="agent", changed=changed)
        except Exception as ex:  # noqa: BLE001 — agent hiccup shouldn't crash the loop
            emit(type="agent_error", detail=str(ex)[:200])

        # 2) Run the checks in order; stop at the first failure.
        scripts = _npm_scripts(project_path)
        failed = False
        for command in checks:
            if _should_skip(command, scripts):
                emit(type="check", command=command, state="skip")
                continue
            emit(type="check", command=command, state="run")
            ok, out, err = run(command, project_path)
            if not ok:
                error_log = (
                    f"Command failed:\n{command}\n\n"
                    f"STDOUT:\n{out[-4000:]}\n\nSTDERR:\n{err[-4000:]}"
                )
                emit(type="check", command=command, state="fail", detail=_first_error(out + err))
                failed = True
                break
            emit(type="check", command=command, state="pass")

        if not failed:
            emit(type="success", attempt=attempt)
            return {"success": True, "attempts": attempt, "error_log": None}

    emit(type="give_up", attempts=max_attempts)
    return {"success": False, "attempts": max_attempts, "error_log": error_log}


# --------------------------------------------------------------------------- #
# CLI: python -m engine.controller <project_path> "<task>"
# --------------------------------------------------------------------------- #
_FRIENDLY = {
    "npm install": "Installing dependencies…",
    "npm run lint": "Checking code quality…",
    "npm run build": "Building your site…",
}


def _cli_printer(e):
    t = e.get("type")
    if t == "attempt":
        print(f"\n— Attempt {e['attempt']}/{e['max']} —")
    elif t == "agent":
        print(f"  Agent edited: {', '.join(e['changed']) or '(no changes)'}")
    elif t == "agent_error":
        print(f"  Agent note: {e['detail']}")
    elif t == "check":
        label = _FRIENDLY.get(e["command"], e["command"])
        state = e["state"]
        if state == "run":
            print(f"  {label}")
        elif state == "pass":
            print(f"    ✓ passed")
        elif state == "skip":
            print(f"    · skipped ({e['command']} — no script)")
        elif state == "fail":
            print(f"    ✗ {e.get('detail', 'failed')}  → repairing…")
    elif t == "success":
        print(f"\n✅ Build passed on attempt {e['attempt']}.")
    elif t == "give_up":
        print(f"\n❌ Still failing after {e['attempts']} attempts.")


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 3:
        print('Usage: python -m engine.controller <project_path> "<task>"')
        raise SystemExit(1)
    result = build_and_repair(sys.argv[1], sys.argv[2], on_event=_cli_printer)
    raise SystemExit(0 if result["success"] else 1)
