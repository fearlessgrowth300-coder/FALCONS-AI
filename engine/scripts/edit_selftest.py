"""Proves the customer edit loop for:
  'Make it more luxury and add a pricing section.'
Rules verified: don't rebuild from scratch, preserve existing layout, improve
colors/typography, add pricing ABOVE FAQ, build after editing (lint+build)."""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from engine import spec as S                       # noqa: E402
from engine.nextgen import site, generator         # noqa: E402
from engine import edit                             # noqa: E402

REQUEST = "Make it more luxury and add a pricing section."

ok_all = True
def check(name, cond, extra=""):
    global ok_all
    print(("  [PASS] " if cond else "  [FAIL] ") + name + (f"  {extra}" if extra else ""))
    ok_all = ok_all and cond


def snapshot(ws: Path) -> dict:
    snap = {}
    for base in ("app", "components"):
        for p in (ws / base).rglob("*"):
            if p.is_file() and p.suffix in (".tsx", ".ts", ".css"):
                snap[str(p.relative_to(ws)).replace("\\", "/")] = p.read_text(encoding="utf-8")
    return snap


def main():
    # Generate a site that HAS an FAQ but NO pricing section.
    spec = S.heuristic_spec("A premium website for Glow Skin Studio, skincare consultations")
    spec["sections"] = ["Hero", "Benefits", "Social proof", "FAQ", "CTA"]

    ws = site.create_workspace("edit-test")
    files = generator.generate_files(spec)
    site._write_files(ws, files)  # noqa: SLF001

    before = snapshot(ws)
    check("baseline has FAQ but no Pricing",
          "components/FAQ.tsx" in before and "components/Pricing.tsx" not in before)

    print(f"\napplying edit: '{REQUEST}'\n")
    result = edit.apply_edit("edit-test", REQUEST, spec,
                             on_event=lambda e: _ev(e), max_attempts=3)
    after = snapshot(ws)

    print("\nAssertions:")
    check("edit build passed (lint + build)", result.get("success") is True)

    # Added a pricing section...
    check("created components/Pricing.tsx", "components/Pricing.tsx" in after)

    # ...ABOVE the FAQ
    page = after.get("app/page.tsx", "")
    pi, fi = page.find("<Pricing />"), page.find("<FAQ />")
    check("page imports Pricing", 'import Pricing from "@/components/Pricing"' in page)
    check("Pricing rendered ABOVE FAQ", pi != -1 and fi != -1 and pi < fi, f"pricing@{pi} faq@{fi}")

    # Improved colors / typography (luxury)
    check("theme.ts updated with gold accent", "#C9A227" in after.get("components/theme.ts", ""))
    check("globals.css got typography polish", "luxury-pass" in after.get("app/globals.css", ""))

    # Did NOT rebuild from scratch — existing components untouched
    preserved = ["Nav", "Hero", "Benefits", "SocialProof", "FAQ", "CTA", "Footer"]
    unchanged = [c for c in preserved
                 if before.get(f"components/{c}.tsx") == after.get(f"components/{c}.tsx")]
    check("existing section components preserved (unchanged)", len(unchanged) == len(preserved),
          f"{len(unchanged)}/{len(preserved)}")

    # Only the expected files changed
    changed = sorted(p for p in set(before) | set(after) if before.get(p) != after.get(p))
    expected = {"components/Pricing.tsx", "components/theme.ts", "app/globals.css", "app/page.tsx"}
    check("only the expected files changed (surgical)", set(changed) <= expected, str(changed))
    check("reported changed set matches", set(result["changed"]) == set(changed), str(result["changed"]))

    print("\n==== " + ("ALL PASSED" if ok_all else "FAILED") + " ====")
    sys.exit(0 if ok_all else 1)


def _ev(e):
    if "message" in e:
        print(f"  · {e['message']}")


if __name__ == "__main__":
    main()
