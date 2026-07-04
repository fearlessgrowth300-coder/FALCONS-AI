"""Proves the self-healing controller loop with REAL vite builds.

Uses a scripted agent that ships buggy code on the first pass (as real models
sometimes do), then fixes it after seeing the actual build error — exactly the
scenario the controller exists to handle. The build failures/successes are real.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from engine import sandbox                      # noqa: E402
from engine.controller import build_and_repair  # noqa: E402

BROKEN = """export default function App() {
  return <div className="p-8">Broken component
}
"""  # missing </div> and closing paren -> vite build fails

FIXED = """export default function App() {
  return (
    <div className="min-h-screen grid place-items-center bg-slate-950 text-slate-100">
      <h1 className="text-3xl font-bold">Repaired by the controller ✅</h1>
    </div>
  );
}
"""

calls = {"n": 0}


def scripted_agent(task, project_path, error_log):
    """First pass: buggy. After an error is reported: fix the root cause."""
    calls["n"] += 1
    app = Path(project_path) / "src" / "App.tsx"
    if error_log is None:
        app.write_text(BROKEN, encoding="utf-8")
    else:
        app.write_text(FIXED, encoding="utf-8")
    return ["src/App.tsx"]


def main():
    project = sandbox.create_workspace("controller-selftest")
    print(f"workspace: {project}")

    events = []
    result = build_and_repair(
        project,
        task="Build a simple landing page.",
        agent=scripted_agent,
        # skip `npm install` in the test so we don't mutate the shared junctioned
        # node_modules; lint auto-skips (template has no lint script); build is real.
        checks=["npm run lint", "npm run build"],
        max_attempts=6,
        on_event=lambda e: (events.append(e), _print(e)),
    )

    print("\nRESULT:", result)

    states = [(e.get("command"), e.get("state")) for e in events if e["type"] == "check"]
    ok = True

    def check(name, cond):
        nonlocal ok
        print(("  [PASS] " if cond else "  [FAIL] ") + name)
        ok = ok and cond

    print("\nAssertions:")
    check("lint was skipped (no script)", ("npm run lint", "skip") in states)
    check("first build FAILED (real vite error caught)", ("npm run build", "fail") in states)
    check("build later PASSED", ("npm run build", "pass") in states)
    check("loop succeeded", result["success"] is True)
    check("took more than one attempt (repair happened)", result["attempts"] >= 2)
    check("agent was called each attempt", calls["n"] == result["attempts"])

    dist_index = Path(project) / "dist" / "index.html"
    check("real build output exists (dist/index.html)", dist_index.is_file())

    print("\n==== " + ("ALL PASSED" if ok else "FAILED") + " ====")
    sys.exit(0 if ok else 1)


def _print(e):
    t = e["type"]
    if t == "attempt":
        print(f"\n— Attempt {e['attempt']}/{e['max']} —")
    elif t == "agent":
        print(f"  agent edited: {e['changed']}")
    elif t == "check":
        print(f"  check {e['command']}: {e['state']}" + (f" ({e.get('detail')})" if e.get("detail") else ""))
    elif t == "success":
        print(f"  SUCCESS on attempt {e['attempt']}")
    elif t == "give_up":
        print(f"  GAVE UP after {e['attempts']}")


if __name__ == "__main__":
    main()
