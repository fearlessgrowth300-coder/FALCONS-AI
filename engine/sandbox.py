"""Isolated per-project workspaces + real Vite builds (the 'sandbox')."""
import os
import shutil
import subprocess
from pathlib import Path
from . import config

# Files/dirs copied from the shared template into every new workspace.
# node_modules is intentionally excluded — we junction to the shared one.
_COPY_ITEMS = [
    "package.json",
    "vite.config.ts",
    "tsconfig.json",
    "tailwind.config.js",
    "postcss.config.js",
    "index.html",
    "src",
]

NPM = "npm.cmd" if os.name == "nt" else "npm"


def workspace_path(project_id: str) -> Path:
    return config.WORKSPACES_DIR / project_id


def exists(project_id: str) -> bool:
    return workspace_path(project_id).is_dir()


def create_workspace(project_id: str) -> Path:
    """Copy the template (minus node_modules) and link the shared node_modules."""
    ws = workspace_path(project_id)
    if ws.exists():
        return ws
    ws.mkdir(parents=True)

    for item in _COPY_ITEMS:
        src = config.TEMPLATE_DIR / item
        dst = ws / item
        if src.is_dir():
            shutil.copytree(src, dst)
        elif src.exists():
            shutil.copy2(src, dst)

    _link_node_modules(ws)
    return ws


def _link_node_modules(ws: Path):
    link = ws / "node_modules"
    target = config.TEMPLATE_DIR / "node_modules"
    if link.exists():
        return
    if os.name == "nt":
        # Directory junction — works without admin / developer mode.
        subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
            text=True,
        )
    else:
        os.symlink(target, link, target_is_directory=True)


def write_files(project_id: str, files) -> list[str]:
    """files: list of {"path": "src/App.tsx", "content": "..."}. Returns written paths."""
    ws = workspace_path(project_id)
    written = []
    for f in files:
        rel = f["path"].strip().lstrip("/\\")
        if ".." in Path(rel).parts:
            continue  # no path traversal
        dst = ws / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(f["content"], encoding="utf-8")
        written.append(rel)
    return written


def read_source(project_id: str) -> dict:
    """Return current src/*.{tsx,ts,css} contents so the router can reason about state."""
    ws = workspace_path(project_id)
    src = ws / "src"
    out = {}
    if not src.is_dir():
        return out
    for p in src.rglob("*"):
        if p.is_file() and p.suffix in (".tsx", ".ts", ".css", ".js", ".jsx"):
            out[str(p.relative_to(ws)).replace("\\", "/")] = p.read_text(encoding="utf-8")
    return out


def build(project_id: str):
    """Run `npm run build`. Returns (ok: bool, log: str, dist: Path|None)."""
    ws = workspace_path(project_id)
    try:
        proc = subprocess.run(
            [NPM, "run", "build"],
            cwd=str(ws),
            capture_output=True,
            text=True,
            timeout=180,
            shell=False,
        )
    except subprocess.TimeoutExpired:
        return False, "Build timed out after 180s.", None
    except FileNotFoundError as e:
        return False, f"npm not found: {e}", None

    log = (proc.stdout or "") + "\n" + (proc.stderr or "")
    ok = proc.returncode == 0 and (ws / "dist" / "index.html").exists()
    return ok, log.strip(), (ws / "dist") if ok else None
