"""Visual QA — steps 9-12 of the customer build pipeline.

start preview -> screenshot (desktop + mobile) -> run the 7-point checklist -> fix.

A green build does NOT mean the site is good, so after building we open the preview
in real Chromium (Playwright) and check:
  1. Is the page blank?           4. Is text readable? (contrast + size)
  2. Is the layout broken?        5. Does mobile look good?
  3. Are buttons visible?         6. Is the CTA clear?
                                  7. Does the page match the customer's business?

The judge is pluggable: `vision_judge` sends the screenshot to a vision model
(premium, needs a vision key); `heuristic_judge` grades the REAL rendered metrics
(deterministic, no key). `judge()` prefers vision, falls back to the checklist.
"""
import functools
import json
import os
import re
import subprocess
import threading
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path

from . import config

ROOT = config.ROOT_DIR  # falconforge/, where node_modules/playwright lives
CAPTURE_SCRIPT = config.ENGINE_DIR / "scripts" / "capture.mjs"
NODE = "node"


# --------------------------------------------------------------------------- #
# Step 9 — start preview (static server over the built output)
# --------------------------------------------------------------------------- #
class Preview:
    def __init__(self, directory: Path):
        handler = functools.partial(_QuietHandler, directory=str(directory))
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.port = self.httpd.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}/"
        self._thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def __enter__(self):
        self._thread.start()
        return self

    def __exit__(self, *exc):
        self.httpd.shutdown()
        self.httpd.server_close()


class _QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):  # silence request logging
        pass


def start_preview(dist_dir) -> Preview:
    return Preview(Path(dist_dir))


# --------------------------------------------------------------------------- #
# Step 10 — screenshot + rendered metrics (desktop + mobile)
# --------------------------------------------------------------------------- #
def capture(url: str, out_desktop=None, out_mobile=None, timeout: int = 90) -> dict:
    args = [NODE, str(CAPTURE_SCRIPT), url,
            str(out_desktop) if out_desktop else "",
            str(out_mobile) if out_mobile else ""]
    try:
        proc = subprocess.run(args, cwd=str(ROOT), capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "capture timed out"}
    out = (proc.stdout or "").strip()
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return {"ok": False, "error": (proc.stderr or out)[:200]}


# --------------------------------------------------------------------------- #
# Step 11 — the 7-point checklist
# --------------------------------------------------------------------------- #
def _biz_context(spec):
    """Return (business_name, industry, keywords) from a spec dict / string / None."""
    if isinstance(spec, dict):
        name = str(spec.get("business_name", "") or "")
        industry = str(spec.get("industry", "") or "")
    elif isinstance(spec, str):
        name, industry = "", spec
    else:
        name, industry = "", ""
    keywords = []
    if industry:
        try:
            from .spec import _INDUSTRIES
            keywords = _INDUSTRIES.get(industry.lower(), [])
        except Exception:  # noqa: BLE001
            keywords = []
    return name, industry, keywords


def heuristic_judge(metrics: dict, spec=None) -> dict:
    """Run the 7-point checklist against the real rendered metrics."""
    if not metrics.get("ok"):
        return {
            "ok": False, "score": 0, "source": "heuristic",
            "checks": [{"name": "renders", "label": "Preview renders", "ok": False,
                        "detail": metrics.get("error", "preview did not render")}],
            "issues": ["The preview did not render."],
            "fix_instruction": "Ensure the page returns valid markup and mounts correctly.",
        }

    d = metrics.get("desktop", {})
    m = metrics.get("mobile", d)
    checks = []

    def add(name, label, ok, detail, fix):
        checks.append({"name": name, "label": label, "ok": ok, "detail": detail, "fix": fix})

    # 1. Blank?
    blank = d.get("textLength", 0) < 30 or d.get("visibleElements", 0) < 6
    add("not_blank", "Page is not blank", not blank,
        f"text={d.get('textLength')} elements={d.get('visibleElements')}",
        "Render real headings and copy so the page has visible content.")

    # 2. Layout broken? (horizontal overflow on desktop)
    lb = d.get("scrollWidth", 0) > d.get("clientWidth", 0) + 8
    add("layout_ok", "Layout is not broken", not lb,
        f"scrollW={d.get('scrollWidth')} vs clientW={d.get('clientWidth')}",
        "Remove fixed pixel widths; use max-width:100% and overflow-x:hidden.")

    # 3. Buttons visible?
    btns = d.get("buttons", 0)
    add("buttons_visible", "Buttons are visible", btns > 0, f"{btns} visible",
        "Add visible, tappable buttons/links for key actions.")

    # 4. Text readable? (contrast + size)
    sampled = d.get("sampled", 0)
    bad = d.get("badContrast", 0)
    unreadable = (d.get("minContrast", 21) < 2.5) or (sampled and bad >= max(6, int(sampled * 0.6))) or (d.get("tinyText", 0) >= 8)
    add("text_readable", "Text is readable", not unreadable,
        f"minContrast={d.get('minContrast')} lowContrast={bad}/{sampled} tiny={d.get('tinyText')}",
        "Increase color contrast between text and background; avoid tiny fonts.")

    # 5. Mobile looks good? (no overflow at 390px)
    mob_bad = m.get("scrollWidth", 0) > m.get("clientWidth", 0) + 8
    add("mobile_ok", "Mobile looks good", not mob_bad,
        f"mobile scrollW={m.get('scrollWidth')} vs clientW={m.get('clientWidth')}",
        "Make the layout responsive so nothing overflows on a 390px-wide screen.")

    # 6. CTA clear?
    cta = d.get("cta")
    add("cta_clear", "CTA is clear", cta is not None,
        (f"'{cta['text']}' {cta['w']}x{cta['h']}" if cta else "no prominent action button found"),
        "Add one prominent call-to-action button with an action word (e.g. Book now).")

    # 7. Matches the business?
    name, industry, keywords = _biz_context(spec)
    if not name and not industry:
        add("matches_business", "Matches the business", True, "no spec provided (skipped)", "")
    else:
        text = (d.get("pageText", "") or "").lower()
        tokens = [t for t in re.split(r"\W+", name.lower()) if len(t) > 2]
        matched = (any(t in text for t in tokens) or
                   (industry and industry.lower().split("_")[0] in text) or
                   any(k in text for k in keywords))
        add("matches_business", "Matches the business", bool(matched),
            f"looked for {tokens or [industry]}",
            f"Use the business name '{name}' and {industry} language in the copy.")

    failed = [c for c in checks if not c["ok"]]
    return {
        "ok": not failed,
        "score": round(100 * (len(checks) - len(failed)) / len(checks)),
        "checks": checks,
        "issues": [c["label"] + ": " + c["detail"] for c in failed],
        "fix_instruction": " ".join(c["fix"] for c in failed if c["fix"]),
        "source": "heuristic",
    }


def vision_judge(screenshot_path, spec=None) -> dict | None:
    """Premium path: a vision model grades the same 7 criteria. None if unavailable."""
    from . import llm
    if not config.LLM_API_KEY:
        return None
    import base64
    try:
        b64 = base64.b64encode(Path(screenshot_path).read_bytes()).decode()
    except OSError:
        return None

    name, industry, _ = _biz_context(spec)
    system = (
        "You are a senior web designer grading a website screenshot against a checklist: "
        "1 page not blank, 2 layout not broken, 3 buttons visible, 4 text readable, "
        "5 mobile looks good, 6 CTA clear, 7 matches the business. "
        'Return STRICT JSON {"ok":bool,"score":0-100,"issues":[string],"fix_instruction":string}. '
        "ok=false if ANY check fails."
    )
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": [
            {"type": "text", "text": f"Business: {name} ({industry}). Grade this page."},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
        ]},
    ]
    try:
        raw = llm.chat(messages, json_mode=True, max_tokens=800)
        v = llm._extract_json(raw)  # noqa: SLF001
        v["source"] = "vision"
        return v
    except Exception:  # noqa: BLE001
        return None


def judge(screenshot_path, metrics: dict, spec=None) -> dict:
    verdict = vision_judge(screenshot_path, spec)
    if verdict and "ok" in verdict:
        verdict.setdefault("issues", [])
        verdict.setdefault("fix_instruction", "")
        verdict.setdefault("score", 100 if verdict["ok"] else 50)
        return verdict
    return heuristic_judge(metrics, spec)


# --------------------------------------------------------------------------- #
# Steps 9-12 — the visual QA + repair loop
# --------------------------------------------------------------------------- #
def run_visual_qa(project_path, repair_agent, spec=None, context: str = "",
                  max_rounds: int = 3, preview_dir: str = "dist", on_event=None) -> dict:
    """Preview -> screenshot (desktop+mobile) -> checklist -> (fix -> rebuild) until it passes."""
    from .controller import run as shell_run

    project_path = Path(project_path)
    dist = project_path / preview_dir
    spec = spec if spec is not None else context

    def emit(**e):
        if on_event:
            on_event(e)

    last = {"ok": False}
    with start_preview(dist) as preview:
        for rnd in range(1, max_rounds + 1):
            emit(type="round", round=rnd, max=max_rounds)
            shot = project_path / f"preview-{rnd}.png"
            shot_m = project_path / f"preview-{rnd}-mobile.png"
            emit(type="screenshot", state="taking")
            metrics = capture(preview.url, shot, shot_m)
            emit(type="screenshot", state="done")

            verdict = judge(shot, metrics, spec)
            emit(type="verdict", ok=verdict.get("ok"), score=verdict.get("score"),
                 checks=verdict.get("checks"), issues=verdict.get("issues"),
                 source=verdict.get("source"))
            last = {**verdict, "screenshot": str(shot), "screenshot_mobile": str(shot_m),
                    "url": preview.url, "rounds": rnd}

            if verdict.get("ok"):
                emit(type="pass", round=rnd)
                return {"success": True, **last}

            emit(type="fix", instruction=verdict.get("fix_instruction", ""))
            try:
                changed = repair_agent(verdict.get("fix_instruction", ""), project_path)
                emit(type="fixed", changed=changed)
            except Exception as ex:  # noqa: BLE001
                emit(type="fix_error", detail=str(ex)[:200])

            emit(type="rebuild", state="run")
            ok, _out, err = shell_run("npm run build", project_path)
            emit(type="rebuild", state="pass" if ok else "fail")
            if not ok:
                return {"success": False, "reason": "rebuild_failed", "error": err[-400:], **last}

    return {"success": False, "reason": "max_rounds", **last}
