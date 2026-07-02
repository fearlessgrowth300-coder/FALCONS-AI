"""FalconForge's OWN persistence layer (Supabase / PostgREST).

Stores users, projects and generation history for the platform itself. Uses the
Supabase SERVICE key (bypasses RLS) via the auto-generated REST API — no extra
SDK needed. Every function is graceful: with no keys configured it no-ops so the
engine still runs fully offline.
"""
import httpx
from . import config

_TIMEOUT = 15.0


def enabled() -> bool:
    return bool(config.SUPABASE_URL and config.SUPABASE_SERVICE_KEY)


def _rest(path: str) -> str:
    return config.SUPABASE_URL.rstrip("/") + "/rest/v1/" + path.lstrip("/")


def _headers(extra=None):
    h = {
        "apikey": config.SUPABASE_SERVICE_KEY,
        "Authorization": f"Bearer {config.SUPABASE_SERVICE_KEY}",
        "Content-Type": "application/json",
    }
    if extra:
        h.update(extra)
    return h


def _post(table: str, row: dict, on_conflict: str = None, upsert: bool = False):
    """Insert (or upsert) a row, returning the stored representation or None."""
    if not enabled():
        return None
    params = {}
    prefer = ["return=representation"]
    if upsert:
        prefer.append("resolution=merge-duplicates")
    if on_conflict:
        params["on_conflict"] = on_conflict
    try:
        r = httpx.post(
            _rest(table),
            headers=_headers({"Prefer": ",".join(prefer)}),
            params=params,
            json=[row],
            timeout=_TIMEOUT,
        )
        if r.status_code < 300:
            data = r.json()
            return data[0] if isinstance(data, list) and data else data
        return {"_error": f"{r.status_code}: {r.text[:200]}"}
    except httpx.HTTPError as e:
        return {"_error": str(e)}


def _get(table: str, params: dict):
    if not enabled():
        return []
    try:
        r = httpx.get(_rest(table), headers=_headers(), params=params, timeout=_TIMEOUT)
        return r.json() if r.status_code < 300 else []
    except httpx.HTTPError:
        return []


# ---- Public API -----------------------------------------------------------

def upsert_user(email: str, name: str = None) -> dict | None:
    if not email:
        return None
    return _post("ff_users", {"email": email, "name": name},
                 on_conflict="email", upsert=True)


def user_id_for(email: str):
    if not email:
        return None
    u = upsert_user(email)
    return u.get("id") if u and "id" in u else None


def upsert_project(project_id: str, name: str = None, user_email: str = None) -> dict | None:
    row = {"project_id": project_id, "name": name}
    uid = user_id_for(user_email) if user_email else None
    if uid:
        row["user_id"] = uid
    return _post("ff_projects", row, on_conflict="project_id", upsert=True)


def add_generation(project_id: str, prompt: str, summary: str = None, app_name: str = None,
                   status: str = "success", commit_hash: str = None,
                   preview_url: str = None, deploy_url: str = None) -> dict | None:
    return _post("ff_generations", {
        "project_id": project_id,
        "prompt": prompt,
        "summary": summary,
        "app_name": app_name,
        "status": status,
        "commit_hash": commit_hash,
        "preview_url": preview_url,
        "deploy_url": deploy_url,
    })


def list_projects(user_email: str = None) -> list:
    params = {"select": "*", "order": "updated_at.desc"}
    if user_email:
        uid = user_id_for(user_email)
        if uid:
            params["user_id"] = f"eq.{uid}"
    return _get("ff_projects", params)


def list_generations(project_id: str) -> list:
    return _get("ff_generations", {
        "select": "*",
        "project_id": f"eq.{project_id}",
        "order": "created_at.desc",
    })
