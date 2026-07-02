"""Step 4 — Version control. Each successful generation becomes a git commit."""
import subprocess
from pathlib import Path
from . import sandbox

GITIGNORE = "node_modules/\ndist/\n"


def _git(ws: Path, *args):
    return subprocess.run(
        ["git", *args], cwd=str(ws), capture_output=True, text=True
    )


def commit(project_id: str, message: str) -> dict:
    """Init repo on first call, then commit the workspace. Returns {ok, hash, detail}."""
    ws = sandbox.workspace_path(project_id)
    if not ws.is_dir():
        return {"ok": False, "hash": None, "detail": "workspace missing"}

    if not (ws / ".git").exists():
        _git(ws, "init")
        _git(ws, "config", "user.email", "engine@falconforge.local")
        _git(ws, "config", "user.name", "FalconForge Engine")
        (ws / ".gitignore").write_text(GITIGNORE, encoding="utf-8")

    _git(ws, "add", "-A")
    res = _git(ws, "commit", "-m", message)
    if res.returncode != 0 and "nothing to commit" in (res.stdout + res.stderr):
        return {"ok": True, "hash": _head(ws), "detail": "no changes"}
    if res.returncode != 0:
        return {"ok": False, "hash": None, "detail": (res.stdout + res.stderr)[:200]}
    return {"ok": True, "hash": _head(ws), "detail": "committed"}


def _head(ws: Path):
    r = _git(ws, "rev-parse", "--short", "HEAD")
    return r.stdout.strip() if r.returncode == 0 else None


def history(project_id: str) -> list:
    ws = sandbox.workspace_path(project_id)
    if not (ws / ".git").exists():
        return []
    r = _git(ws, "log", "--pretty=format:%h|%s", "-n", "20")
    if r.returncode != 0:
        return []
    out = []
    for line in r.stdout.splitlines():
        if "|" in line:
            h, s = line.split("|", 1)
            out.append({"hash": h, "message": s})
    return out
