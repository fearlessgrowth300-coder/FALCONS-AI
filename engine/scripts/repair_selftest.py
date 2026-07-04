"""Proves the repair loop:
  - stops only when BOTH `npm run lint` and `npm run build` pass
  - fixes are SURGICAL: only the implicated file changes (no whole-app rewrite)
  - a build-only error (lint clean) and a lint-only error (build clean) are both handled

Real next build + next lint. Uses a scripted surgical agent (restores the
implicated file) so no LLM key is needed; the checks are all real.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from engine import spec as S                      # noqa: E402
from engine.nextgen import site, generator        # noqa: E402
from engine import repair                          # noqa: E402

PROMPT = "A premium website for Glow Skin Studio, skincare for women with dry skin, to sell consultation calls"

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


def scripted_surgical(pristine):
    """Only rewrites the file(s) named in the error, restoring correct content."""
    def agent(task, project_path, error_log):
        if not error_log:
            return []
        rels = repair.implicated_files(error_log)
        project_path = Path(project_path)
        changed = []
        for rel in rels:
            if rel in pristine:
                (project_path / rel).write_text(pristine[rel], encoding="utf-8")
                changed.append(rel)
        return changed
    return agent


def setup(project_id):
    spec = S.heuristic_spec(PROMPT)
    ws = site.create_workspace(project_id)
    files = generator.generate_files(spec)
    site._write_files(ws, files)  # noqa: SLF001
    return ws


def run_case(title, project_id, break_fn, expect_first_fail):
    print(f"\n{title}")
    ws = setup(project_id)
    pristine = snapshot(ws)

    break_fn(ws)                       # inject the error
    snap_broken = snapshot(ws)

    events = []
    result = repair.repair_loop(ws, agent=scripted_surgical(pristine),
                                max_attempts=4, on_event=events.append)

    first_fail = next((e["command"] for e in events if e["type"] == "check" and e["state"] == "fail"), None)
    lint_passed = any(e["type"] == "check" and e["command"] == "npm run lint" and e["state"] == "pass" for e in events)
    build_passed = any(e["type"] == "check" and e["command"] == "npm run build" and e["state"] == "pass" for e in events)

    snap_final = snapshot(ws)
    changed = sorted(p for p in snap_broken if snap_broken.get(p) != snap_final.get(p))

    check("loop succeeded", result.get("success") is True)
    check(f"first failing check was {expect_first_fail}", first_fail == expect_first_fail, f"got {first_fail}")
    check("BOTH lint and build passed", lint_passed and build_passed)
    check("repair was surgical (only the broken file changed)", len(changed) == 1, str(changed))
    return changed


def break_build(ws: Path):
    # Break a relative import so `next build` fails but eslint stays clean.
    hero = ws / "components" / "Hero.tsx"
    hero.write_text(hero.read_text(encoding="utf-8").replace('from "./Placeholder"', 'from "./PlaceholderX"'),
                    encoding="utf-8")


def break_lint(ws: Path):
    # Add a console statement -> eslint no-console:error fails, build still passes.
    footer = ws / "components" / "Footer.tsx"
    txt = footer.read_text(encoding="utf-8").replace("return (", 'console.log("debug");\n  return (', 1)
    footer.write_text(txt, encoding="utf-8")


def main():
    a = run_case("[A] Build error (lint clean) -> surgical fix -> both pass",
                 "repair-test-a", break_build, "npm run build")
    check("build case changed Hero.tsx only", a == ["components/Hero.tsx"], str(a))

    b = run_case("[B] Lint-only error (build clean) -> surgical fix -> both pass",
                 "repair-test-b", break_lint, "npm run lint")
    check("lint case changed Footer.tsx only", b == ["components/Footer.tsx"], str(b))

    print("\n==== " + ("ALL PASSED" if ok_all else "FAILED") + " ====")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
