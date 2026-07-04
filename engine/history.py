"""Version control — every generation and every edit becomes a git checkpoint.

Each project workspace is its own git repo. A checkpoint is a commit, so the
customer can see the history and roll back to any previous version. node_modules
(a junction to the shared template) and .next are git-ignored so commits stay
small and fast.
"""
import subprocess
from pathlib import Path

from . import config

GITIGNORE = "node_modules/\n.next/\ndist/\nout/\npreview-*.png\n"


def _git(ws: Path, *args, timeout: int = 60):
    return subprocess.run(["git", *args], cwd=str(ws), capture_output=True,
                          text=True, timeout=timeout)


def _ws(project_id: str) -> Path:
    return config.WORKSPACES_DIR / project_id


def init(project_id: str) -> None:
    ws = _ws(project_id)
    if (ws / ".git").exists():
        return
    _git(ws, "init")
    _git(ws, "config", "user.email", "engine@falconforge.local")
    _git(ws, "config", "user.name", "FalconForge Engine")
    _git(ws, "config", "core.autocrlf", "false")
    (ws / ".gitignore").write_text(GITIGNORE, encoding="utf-8")


def checkpoint(project_id: str, message: str) -> dict:
    """Commit the current state. Returns {ok, hash, detail}."""
    ws = _ws(project_id)
    if not ws.is_dir():
        return {"ok": False, "hash": None, "detail": "workspace missing"}
    init(project_id)
    _git(ws, "add", "-A")
    res = _git(ws, "commit", "-m", message)
    combined = res.stdout + res.stderr
    if res.returncode != 0 and "nothing to commit" in combined:
        return {"ok": True, "hash": head(project_id), "detail": "no changes"}
    if res.returncode != 0:
        return {"ok": False, "hash": None, "detail": combined[:200]}
    return {"ok": True, "hash": head(project_id), "detail": "committed"}


def head(project_id: str):
    r = _git(_ws(project_id), "rev-parse", "--short", "HEAD")
    return r.stdout.strip() if r.returncode == 0 else None


def history(project_id: str) -> list:
    ws = _ws(project_id)
    if not (ws / ".git").exists():
        return []
    r = _git(ws, "log", "--pretty=format:%h\t%s\t%cI", "-n", "50")
    if r.returncode != 0:
        return []
    out = []
    for line in r.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) >= 2:
            out.append({"hash": parts[0], "message": parts[1],
                        "date": parts[2] if len(parts) > 2 else ""})
    return out


def restore(project_id: str, ref: str) -> dict:
    """Restore the working files to a previous checkpoint (does not lose history —
    the restored state can be committed as a new checkpoint). Returns {ok, detail}."""
    ws = _ws(project_id)
    if not (ws / ".git").exists():
        return {"ok": False, "detail": "no history"}
    res = _git(ws, "checkout", ref, "--", ".")
    if res.returncode != 0:
        return {"ok": False, "detail": (res.stdout + res.stderr)[:200]}
    return {"ok": True, "detail": f"restored to {ref}"}
