"""Create a Next.js workspace from the shared template and build it.

Reuses the node_modules-junction trick (install once, link per project) so each
generated site builds without a fresh `npm install`.
"""
import os
import shutil
import subprocess
from pathlib import Path

from .. import config
from ..controller import build_and_repair
from . import generator

NEXT_TEMPLATE = config.ENGINE_DIR / "nextgen" / "template"
_COPY_ITEMS = ["package.json", "next.config.mjs", "tsconfig.json",
               "postcss.config.mjs", "tailwind.config.ts", ".eslintrc.json", "app"]


def _link_node_modules(ws: Path):
    link = ws / "node_modules"
    target = NEXT_TEMPLATE / "node_modules"
    if link.exists():
        return
    if os.name == "nt":
        subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                       capture_output=True, text=True)
    else:
        os.symlink(target, link, target_is_directory=True)


def create_workspace(project_id: str) -> Path:
    ws = config.WORKSPACES_DIR / project_id
    if not ws.exists():
        ws.mkdir(parents=True)
        for item in _COPY_ITEMS:
            src = NEXT_TEMPLATE / item
            dst = ws / item
            if src.is_dir():
                shutil.copytree(src, dst)
            elif src.exists():
                shutil.copy2(src, dst)
    _link_node_modules(ws)
    return ws


def _write_files(ws: Path, files: dict) -> list:
    written = []
    for rel, content in files.items():
        if ".." in Path(rel).parts:
            continue
        dst = ws / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(content, encoding="utf-8")
        written.append(rel)
    return written


def build_site(project_id: str, spec: dict, on_event=None, max_attempts: int = 4) -> dict:
    """Generate a Next.js site from the spec and build it (with repair). Returns
    {success, attempts, files, workspace, error_log}."""
    ws = create_workspace(project_id)

    files = generator.generate_files(spec)
    written = _write_files(ws, files)

    from ..repair import surgical_repair, LINT_AND_BUILD

    result = build_and_repair(
        ws,
        task=f"Build the Next.js site for {spec.get('business_name')}",
        agent=surgical_repair,          # surgical: no-ops when clean, minimal fix on error
        checks=LINT_AND_BUILD,          # BOTH lint and build must pass
        max_attempts=max_attempts,
        on_event=on_event,
    )
    # Version control: checkpoint the generated site.
    if result.get("success"):
        from ..history import checkpoint
        result["checkpoint"] = checkpoint(project_id, f"Generate: {spec.get('business_name', 'site')}")

    result["files"] = written
    result["workspace"] = str(ws)
    return result
