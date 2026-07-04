"""The full 13-step customer build pipeline, composed into one call.

 1 receive prompt        -> build_site(prompt=...)
 2 prompt -> spec        -> spec_fn
 3 generate files        -> coder
 4 save files            -> sandbox
 5 run build             -> controller.build_and_repair
 6 build fails -> repair  |
 7 repair files          |  (repair agent, only fires on failure)
 8 build again           |
 9 start preview         -> visualqa.run_visual_qa
10 screenshot            |
11 judge visual quality  |
12 fix bad layout        |
13 show preview          -> return preview_url + screenshot + verdict

Every agent (spec/coder/repair/visual-repair) is pluggable. Defaults use the
engine's LLM agents; tests inject deterministic ones. Customer-facing `on_event`
messages are calm and branded — never raw logs.
"""
from pathlib import Path

from . import sandbox
from .controller import build_and_repair


def _default_spec_fn(prompt: str) -> dict:
    from . import spec as spec_mod
    return spec_mod.generate_spec(prompt)


def _spec_to_brief(spec: dict) -> str:
    """Flatten the structured spec into a rich brief the coder can build from."""
    style = spec.get("style", {})
    return (
        f"Business: {spec.get('business_name')} ({spec.get('industry')} industry).\n"
        f"Audience: {spec.get('target_audience')}.\n"
        f"Goal: {spec.get('goal')}.\n"
        f"Sections (in order): {', '.join(spec.get('sections', []))}.\n"
        f"Tone: {style.get('tone')}. Colors: {', '.join(style.get('colors', []))}. "
        f"Layout: {style.get('layout')}.\n"
        f"Must include features: {', '.join(spec.get('features', []))}."
    )


def _default_coder(prompt: str, spec: dict):
    from .agents import coder
    name = str(spec.get("business_name", "site"))
    slug = "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-") or "site"
    plan = {
        "app_name": slug,
        "summary": spec.get("goal", prompt),
        "files_to_change": ["src/App.tsx"],
        "notes_for_coder": _spec_to_brief(spec),
    }
    return coder.generate(prompt, plan, {})


def _default_repair(fix_instruction: str, project_path):
    """LLM repair agent for both build errors and layout fixes."""
    from .controller import llm_agent
    return llm_agent(fix_instruction, project_path, error_log=None)


def build_site(
    project_id: str,
    prompt: str,
    *,
    spec_fn=_default_spec_fn,
    coder=_default_coder,
    build_repair=None,
    visual_repair=None,
    max_build_attempts: int = 6,
    max_visual_rounds: int = 3,
    on_event=None,
) -> dict:
    from . import visualqa

    def emit(message, **kw):
        if on_event:
            on_event({"message": message, **kw})

    # 1) Receive prompt / prepare workspace
    emit("Setting up your project…", step=1)
    sandbox.create_workspace(project_id)
    ws = sandbox.workspace_path(project_id)

    # 2) Prompt -> spec
    emit("Understanding your business…", step=2)
    spec = spec_fn(prompt)

    # 3) Generate files  4) Save files
    emit("Designing and writing your website…", step=3)
    files = coder(prompt, spec)
    sandbox.write_files(project_id, files)
    emit("Saving your files…", step=4)

    # 5-8) Build, and repair-on-failure until green.
    #   The build-repair agent is a no-op on the first (already-generated) pass and
    #   only edits code when a real build error is reported.
    def _repair_agent(task, project_path, error_log):
        if not error_log:
            return []  # attempt 1: build the files we already generated
        if build_repair:
            return build_repair(error_log, project_path)
        from .controller import llm_agent
        return llm_agent(task, project_path, error_log=error_log)

    emit("Building your site…", step=5)
    build_result = build_and_repair(
        ws, task=f"Build this website: {prompt}",
        agent=_repair_agent, max_attempts=max_build_attempts,
        on_event=lambda e: _build_event(e, emit),
    )
    if not build_result["success"]:
        emit("We hit a snag building the site.", step=8, ok=False)
        return {"success": False, "stage": "build", "detail": build_result}

    # 9-12) Visual QA + layout repair.
    emit("Checking how your site looks…", step=9)
    vrepair = visual_repair or (lambda fix, p: _default_repair(fix, p))
    visual_result = visualqa.run_visual_qa(
        ws, repair_agent=vrepair, spec=spec,
        max_rounds=max_visual_rounds,
        on_event=lambda e: _visual_event(e, emit),
    )

    # 13) Show preview
    emit("Your website is ready.", step=13, ok=True)
    return {
        "success": True,
        "project_id": project_id,
        "preview_url": f"/preview/{project_id}/index.html",
        "screenshot": visual_result.get("screenshot"),
        "visual": {k: visual_result.get(k) for k in ("ok", "score", "issues", "source", "rounds")},
        "build_attempts": build_result["attempts"],
        "spec": spec,
    }


def _build_event(e, emit):
    if e["type"] == "check" and e.get("state") == "fail":
        emit("Fixing a build issue…", step=6)
    elif e["type"] == "check" and e.get("command") == "npm run build" and e.get("state") == "pass":
        emit("Your site built successfully…", step=8)


def _visual_event(e, emit):
    if e["type"] == "verdict" and not e.get("ok"):
        emit("Improving the layout…", step=12)
    elif e["type"] == "pass":
        emit("The layout looks great…", step=12, ok=True)
