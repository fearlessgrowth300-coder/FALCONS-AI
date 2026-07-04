"""Proves the Next.js generator: spec -> multi-component site -> REAL next build,
and that the codegen rules hold (no external images, only allowed packages,
responsive, strong CTA)."""
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from engine import spec as S            # noqa: E402
from engine.nextgen import site         # noqa: E402

PROMPT = "Build me a premium website for Glow Skin Studio, skincare for women with dry skin, to sell skincare consultation calls"

ok_all = True
def check(name, cond, extra=""):
    global ok_all
    print(("  [PASS] " if cond else "  [FAIL] ") + name + (f"  {extra}" if extra else ""))
    ok_all = ok_all and cond


def main():
    spec = S.heuristic_spec(PROMPT)
    print("spec sections:", spec["sections"])
    print("building Next.js site (real `next build`, may take ~30-90s)...\n")

    result = site.build_site("nextgen-test", spec,
                             on_event=lambda e: _ev(e), max_attempts=2)
    ws = Path(result["workspace"])
    print("\nresult:", {k: result[k] for k in ("success", "attempts") if k in result})

    print("\nAssertions:")
    check("real `next build` passed", result.get("success") is True)

    # multi-component, clean structure
    comps = {p for p in result["files"] if p.startswith("components/")}
    check("generated multiple components", len(comps) >= 5, f"{len(comps)} components")
    for need in ["components/Hero.tsx", "components/CTA.tsx", "components/theme.ts", "app/page.tsx"]:
        check(f"has {need}", need in result["files"])

    # gather generated source
    src = ""
    for rel in result["files"]:
        src += (ws / rel).read_text(encoding="utf-8") + "\n"

    # Rule: no external/broken images
    check("no external image URLs (http/https)", "http://" not in src and "https://" not in src)
    check("uses self-contained Placeholder", "Placeholder" in src)

    # Rule: only available packages (react/next + relative/@ imports)
    bad_imports = []
    for m in re.finditer(r'import\s+.*?from\s+["\']([^"\']+)["\']', src):
        mod = m.group(1)
        if mod.startswith(".") or mod.startswith("@/") or mod in ("react", "react-dom") or mod.startswith("next"):
            continue
        bad_imports.append(mod)
    check("no unavailable-package imports", not bad_imports, str(bad_imports))

    # Rule: responsive
    check("responsive breakpoints used (sm:/lg:)", ("sm:" in src and "lg:" in src))

    # Rule: strong CTA
    cta = (ws / "components" / "CTA.tsx").read_text(encoding="utf-8")
    check("strong CTA section (#cta anchor + button)", 'id="cta"' in cta and "<a" in cta)

    # premium: uses theme colors + gradients
    check("premium styling (theme + gradient)", "linear-gradient" in src and "theme.primary" in src)

    print("\n==== " + ("ALL PASSED" if ok_all else "FAILED") + " ====")
    sys.exit(0 if ok_all else 1)


def _ev(e):
    if e["type"] == "check":
        print(f"  build check {e['command']}: {e['state']}" + (f" ({e.get('detail')})" if e.get("detail") else ""))
    elif e["type"] == "success":
        print(f"  BUILD PASSED (attempt {e['attempt']})")
    elif e["type"] == "give_up":
        print(f"  BUILD GAVE UP after {e['attempts']}")


if __name__ == "__main__":
    main()
