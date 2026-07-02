"""Step 5 — Production publishing. Deploys the built dist/ to Vercel's CDN.

Graceful: with no VERCEL_TOKEN we return guidance instead of failing. The local
preview URL always works regardless.
"""
import base64
import hashlib
import httpx
from pathlib import Path
from . import sandbox, config


def _collect_dist_files(dist: Path):
    files = []
    for p in dist.rglob("*"):
        if p.is_file():
            rel = str(p.relative_to(dist)).replace("\\", "/")
            data = p.read_bytes()
            sha = hashlib.sha1(data).hexdigest()
            files.append((rel, data, sha))
    return files


def deploy(project_id: str, app_name: str) -> dict:
    """Deploy dist/ to Vercel. Returns {ok, url, detail}."""
    ws = sandbox.workspace_path(project_id)
    dist = ws / "dist"
    if not (dist / "index.html").exists():
        return {"ok": False, "url": None, "detail": "No build output to deploy."}

    if not config.VERCEL_TOKEN:
        return {
            "ok": False,
            "url": None,
            "detail": "No VERCEL_TOKEN set — skipped. Add one (free Hobby, no card) to publish live.",
        }

    files = _collect_dist_files(dist)
    params = {}
    if config.VERCEL_TEAM_ID:
        params["teamId"] = config.VERCEL_TEAM_ID
    headers = {"Authorization": f"Bearer {config.VERCEL_TOKEN}"}

    try:
        # 1) upload each file by sha
        with httpx.Client(timeout=60.0) as client:
            for rel, data, sha in files:
                up = client.post(
                    "https://api.vercel.com/v2/files",
                    params=params,
                    headers={**headers, "x-vercel-digest": sha, "Content-Type": "application/octet-stream"},
                    content=data,
                )
                if up.status_code >= 300:
                    return {"ok": False, "url": None, "detail": f"file upload failed: {up.status_code} {up.text[:150]}"}

            # 2) create the deployment referencing uploaded shas
            payload = {
                "name": app_name or "forge-app",
                "files": [{"file": rel, "sha": sha, "size": len(data)} for rel, data, sha in files],
                "projectSettings": {"framework": None},
                "target": "production",
            }
            dep = client.post(
                "https://api.vercel.com/v13/deployments",
                params=params,
                headers=headers,
                json=payload,
            )
            if dep.status_code >= 300:
                return {"ok": False, "url": None, "detail": f"deploy failed: {dep.status_code} {dep.text[:200]}"}
            url = dep.json().get("url")
            return {"ok": True, "url": f"https://{url}" if url else None, "detail": "deployed to Vercel"}
    except httpx.HTTPError as e:
        return {"ok": False, "url": None, "detail": f"Vercel network error: {e}"}
