"""The customer edit loop.

Takes a natural-language change to an EXISTING generated Next.js site and applies
it surgically — it does NOT rebuild from scratch:

    Update the existing generated website.
    Customer request: <request>
    Rules: don't rebuild from scratch; preserve the working layout; improve
    colors/spacing/typography/CTA; add sections at the requested position;
    run build after editing; fix any errors.

Two edit kinds are handled deterministically (verifiable, no key needed):
  - style pass ("make it more luxury")  -> theme.ts + globals.css
  - add a section at a position         -> new component + wired into page.tsx
Open-ended requests fall through to the LLM edit agent. After editing, the
lint+build repair loop runs and fixes any errors.
"""
import re
from pathlib import Path

from . import config
from .nextgen import generator
from . import repair

# request keyword -> section component key understood by the generator
_SECTION_WORDS = {
    "pricing": "pricing", "price": "pricing", "plans": "pricing",
    "faq": "faq", "questions": "faq",
    "testimonial": "testimonials", "testimonials": "testimonials", "reviews": "testimonials",
    "benefit": "benefits", "benefits": "benefits", "features": "features",
    "problem": "problem", "solution": "solution",
}
# target word (for positioning) -> component name as rendered in page.tsx
_TARGET_TO_COMP = {
    "faq": "FAQ", "pricing": "Pricing", "cta": "CTA", "footer": "Footer",
    "hero": "Hero", "benefits": "Benefits", "testimonials": "SocialProof",
    "social": "SocialProof", "problem": "Problem", "solution": "Solution",
}

_LUXURY_WORDS = ["luxury", "luxurious", "premium", "elegant", "high-end", "high end",
                 "upscale", "sophisticated", "classy", "expensive", "exclusive"]


def plan_edit(request: str) -> dict:
    """Parse the request into a structured edit plan."""
    r = (request or "").lower()
    luxury = any(w in r for w in _LUXURY_WORDS)

    add_sections = []
    for m in re.finditer(r"add (?:a |an |the )?([a-z]+)", r):
        word = m.group(1)
        key = _SECTION_WORDS.get(word)
        if not key:
            continue
        # position: "above/before X" or "below/after X"
        direction, target = "above", "FAQ"  # default: sections go above FAQ
        pos = re.search(r"(above|below|before|after)\s+(?:the\s+)?([a-z]+)", r)
        if pos:
            direction = "above" if pos.group(1) in ("above", "before") else "below"
            target = _TARGET_TO_COMP.get(pos.group(2), "FAQ")
        # pricing rule: default above FAQ (per the edit rules)
        add_sections.append({"key": key, "direction": direction, "target": target})

    return {"luxury": luxury, "add_sections": add_sections, "raw": request}


def _wire_component(src: str, comp: str, direction: str, target: str) -> str:
    """Add the import and insert <comp /> above/below <target /> in page.tsx."""
    if f"import {comp} " not in src:
        lines = src.split("\n")
        last = max((i for i, l in enumerate(lines)
                    if l.startswith("import ") and "@/components/" in l), default=-1)
        lines.insert(last + 1, f'import {comp} from "@/components/{comp}";')
        src = "\n".join(lines)

    if f"<{comp} />" not in src:
        pat = re.compile(r"^(\s*)<" + re.escape(target) + r"\s*/>\s*$", re.M)
        m = pat.search(src)
        if m:
            indent = m.group(1)
            if direction == "above":
                src = src[:m.start()] + f"{indent}<{comp} />\n" + src[m.start():]
            else:
                src = src[:m.end()] + f"\n{indent}<{comp} />" + src[m.end():]
        else:
            for fb in ("CTA", "Footer"):
                m2 = re.search(r"^(\s*)<" + fb + r"\s*/>\s*$", src, re.M)
                if m2:
                    src = src[:m2.start()] + f"{m2.group(1)}<{comp} />\n" + src[m2.start():]
                    break
    return src


def apply_edit(project_id: str, request: str, spec: dict, on_event=None,
               max_attempts: int = 4) -> dict:
    ws = config.WORKSPACES_DIR / project_id

    def emit(message, **kw):
        if on_event:
            on_event({"message": message, **kw})

    plan = plan_edit(request)
    emit("Reading your request…", step="plan", plan=plan)
    changed = []

    page = ws / "app" / "page.tsx"
    page_src = page.read_text(encoding="utf-8")
    src = page_src

    # 1) Add requested sections (new component + wire into the page, in place).
    for sec in plan["add_sections"]:
        res = generator.render_section_component(spec, sec["key"])
        if not res:
            continue
        comp, content = res
        emit(f"Adding a {sec['key']} section {sec['direction']} {sec['target']}…", step="add_section")
        comp_file = ws / "components" / f"{comp}.tsx"
        if not comp_file.exists():
            comp_file.write_text(content, encoding="utf-8")
            changed.append(f"components/{comp}.tsx")
        src = _wire_component(src, comp, sec["direction"], sec["target"])

    # 2) Luxury style pass (colors via theme.ts, typography/spacing via globals.css).
    if plan["luxury"]:
        emit("Improving colors, spacing and typography…", step="style")
        theme_ts = generator.render_theme_ts(generator.luxury_theme(spec))
        (ws / "components" / "theme.ts").write_text(theme_ts, encoding="utf-8")
        changed.append("components/theme.ts")
        gcss = ws / "app" / "globals.css"
        g = gcss.read_text(encoding="utf-8")
        if "luxury-pass" not in g:
            gcss.write_text(g + generator.LUXURY_CSS, encoding="utf-8")
            changed.append("app/globals.css")

    # Persist the page only if it actually changed (preserve working layout otherwise).
    if src != page_src:
        page.write_text(src, encoding="utf-8")
        changed.append("app/page.tsx")

    # 3) Run build after editing, fixing any errors (lint + build must both pass).
    emit("Rebuilding your site…", step="build")
    result = repair.repair_loop(ws, max_attempts=max_attempts, on_event=on_event)

    # Version control: checkpoint the edit so it can be rolled back.
    cp = None
    if result.get("success"):
        from .history import checkpoint
        cp = checkpoint(project_id, f"Edit: {request[:60]}")

    emit("Your changes are ready." if result.get("success") else "Could not finish the edit.",
         step="done", ok=result.get("success"))

    return {"success": result.get("success"), "changed": sorted(set(changed)),
            "plan": plan, "build": result, "checkpoint": cp}
