"""The pipeline. Orchestrates Router -> Codegen+Sandbox -> DB -> Git -> Deploy,
yielding streaming events (dicts) the API turns into NDJSON."""
import time
import traceback
from . import sandbox, vcs, deploy, config, store
from .agents import router, coder, debugger, database


def _ev(t, **kw):
    return {"t": t, **kw}


def run(project_id: str, prompt: str, do_deploy: bool = False, user_email: str = None):
    """Generator yielding pipeline events. Never raises — errors become events."""
    try:
        # ensure workspace exists
        is_new = not sandbox.exists(project_id)
        sandbox.create_workspace(project_id)
        current = sandbox.read_source(project_id)

        # ---- Step 1: Router / plan ----
        yield _ev("step", id="plan", label="Planning changes", state="active")
        plan = router.plan(prompt, current)
        # persist the project row (upserts the user too, if an email is provided)
        store.upsert_project(project_id, name=plan.get("app_name"), user_email=user_email)
        yield _ev("step", id="plan", label="Planning changes", state="done",
                  detail=plan.get("summary"))

        # ---- Step 2: Code generation ----
        yield _ev("step", id="code", label="Writing React + Tailwind code", state="active")
        files = coder.generate(prompt, plan, current)
        if not files:
            yield _ev("step", id="code", label="Writing React + Tailwind code",
                      state="error", detail="Model returned no files.")
            store.add_generation(project_id, prompt, summary=plan.get("summary"),
                                 app_name=plan.get("app_name"), status="error")
            yield _ev("error", detail="Code generation produced no files.")
            return
        sandbox.write_files(project_id, files)
        yield _ev("step", id="code", label="Writing React + Tailwind code", state="done",
                  detail=f"{len(files)} file(s) written")

        # ---- Step 2b: Sandbox build + auto-debug loop ----
        yield _ev("step", id="build", label="Building in sandbox", state="active")
        ok, log, _ = sandbox.build(project_id)
        attempts = 0
        while not ok and attempts < config.MAX_DEBUG_ITERATIONS:
            attempts += 1
            yield _ev("step", id="build",
                      label=f"Auto-debugging build (pass {attempts})", state="active",
                      detail=_first_error(log))
            src = sandbox.read_source(project_id)
            try:
                fixes = debugger.fix(log, src)
            except Exception as e:  # noqa: BLE001
                fixes = []
                log += f"\n[debugger error] {e}"
            if fixes:
                sandbox.write_files(project_id, fixes)
            ok, log, _ = sandbox.build(project_id)

        if not ok:
            yield _ev("step", id="build", label="Building in sandbox", state="error",
                      detail=_first_error(log))
            store.add_generation(project_id, prompt, summary=plan.get("summary"),
                                 app_name=plan.get("app_name"), status="build_failed")
            yield _ev("error", detail="Build failed after auto-debug attempts.",
                      log=log[-1500:])
            return
        yield _ev("step", id="build", label="Building in sandbox", state="done",
                  detail=("clean on first try" if attempts == 0 else f"fixed after {attempts} pass(es)"))

        # ---- Step 3: Database (conditional) ----
        db_info = None
        if plan.get("needs_database"):
            yield _ev("step", id="db", label="Provisioning database (Supabase)", state="active")
            schema = database.design(prompt, plan)
            # persist schema.sql into the project
            ws = sandbox.workspace_path(project_id)
            (ws / "supabase").mkdir(exist_ok=True)
            (ws / "supabase" / "schema.sql").write_text(schema.get("sql", ""), encoding="utf-8")
            applied = database.apply(schema.get("sql", ""))
            db_info = {"tables": schema.get("tables", []), "summary": schema.get("summary"),
                       **applied}
            yield _ev("step", id="db", label="Provisioning database (Supabase)", state="done",
                      detail=(applied["detail"]))

        # ---- Step 4: Git commit ----
        yield _ev("step", id="git", label="Committing to version control", state="active")
        msg = ("Initial: " if is_new else "Update: ") + (plan.get("summary") or prompt)[:72]
        commit = vcs.commit(project_id, msg)
        yield _ev("step", id="git", label="Committing to version control",
                  state="done" if commit["ok"] else "error",
                  detail=(f"commit {commit['hash']}" if commit["ok"] else commit["detail"]))

        # ---- Step 5: Deploy (optional) ----
        deploy_info = None
        if do_deploy:
            yield _ev("step", id="deploy", label="Publishing to CDN (Vercel)", state="active")
            deploy_info = deploy.deploy(project_id, plan.get("app_name", "forge-app"))
            yield _ev("step", id="deploy", label="Publishing to CDN (Vercel)",
                      state="done" if deploy_info["ok"] else "error",
                      detail=deploy_info["detail"])

        # ---- Persist generation + Result ----
        preview_url = f"/preview/{project_id}/index.html?t={int(time.time())}"
        deploy_url = (deploy_info or {}).get("url") if deploy_info else None
        store.add_generation(
            project_id, prompt, summary=plan.get("summary"),
            app_name=plan.get("app_name"), status="success",
            commit_hash=commit.get("hash"), preview_url=preview_url, deploy_url=deploy_url,
        )
        yield _ev(
            "result",
            project_id=project_id,
            app_name=plan.get("app_name"),
            summary=plan.get("summary"),
            preview_url=preview_url,
            commit=commit,
            database=db_info,
            deploy=deploy_info,
            history=vcs.history(project_id),
            persisted=store.enabled(),
        )
    except Exception as e:  # noqa: BLE001
        yield _ev("error", detail=str(e), trace=traceback.format_exc()[-1200:])


def _first_error(log: str) -> str:
    for line in log.splitlines():
        low = line.lower()
        if "error" in low or "failed" in low or "not found" in low:
            return line.strip()[:180]
    return (log.strip().splitlines() or ["build failed"])[-1][:180]
