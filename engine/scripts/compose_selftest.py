"""Proves all 13 steps compose into one build_site() call (happy path).

Uses scripted spec/coder agents (no LLM) so the composition is deterministic;
the build + preview + screenshot + judge are all REAL. Repair branches are
covered by controller_selftest.py and visualqa_selftest.py.
"""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from engine import full_pipeline  # noqa: E402

GOOD_APP = """export default function App() {
  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="px-6 py-24 text-center max-w-3xl mx-auto">
        <h1 className="text-5xl font-extrabold">Aurora Skincare</h1>
        <p className="mt-6 opacity-80">Premium plant-based skincare for radiant skin.</p>
        <a href="#" className="inline-block mt-8 px-7 py-3 rounded-xl bg-indigo-500 text-white font-semibold">Book now</a>
      </header>
      <section className="px-6 py-16 max-w-4xl mx-auto grid sm:grid-cols-3 gap-5">
        <div className="rounded-2xl p-6 border border-white/10"><h3>Clean</h3><p className="opacity-70 mt-2">No nasties.</p></div>
        <div className="rounded-2xl p-6 border border-white/10"><h3>Tested</h3><p className="opacity-70 mt-2">Derm approved.</p></div>
        <div className="rounded-2xl p-6 border border-white/10"><h3>Kind</h3><p className="opacity-70 mt-2">Cruelty free.</p></div>
      </section>
      <footer className="px-6 py-10 text-center opacity-60">Aurora Skincare</footer>
    </div>
  );
}
"""


def scripted_spec(prompt):
    return {"app_name": "aurora-skincare", "summary": prompt}


def scripted_coder(prompt, spec):
    return [{"path": "src/App.tsx", "content": GOOD_APP}]


def main():
    events = []
    result = full_pipeline.build_site(
        "compose-test", "A premium website for my skincare brand",
        spec_fn=scripted_spec, coder=scripted_coder,
        on_event=lambda e: (events.append(e), print(f"  [{e.get('step')}] {e['message']}")),
    )

    steps_seen = sorted({e.get("step") for e in events if e.get("step")})
    print("\n  steps emitted:", steps_seen)
    print("  result:", {k: result.get(k) for k in ("success", "preview_url", "build_attempts")})
    print("  visual:", result.get("visual"))

    ok = True
    def check(n, c):
        nonlocal ok
        print(("  [PASS] " if c else "  [FAIL] ") + n)
        ok = ok and c

    print("\nAssertions:")
    check("pipeline succeeded end-to-end", result.get("success") is True)
    check("emitted setup+understand+build+visual+ready steps", set([1, 2, 5, 9, 13]).issubset(set(steps_seen)))
    check("returned a preview_url", bool(result.get("preview_url")))
    check("captured a real screenshot", result.get("screenshot") and Path(result["screenshot"]).is_file())
    check("visual verdict passed", result.get("visual", {}).get("ok") is True)
    check("built without needing repair (1 attempt)", result.get("build_attempts") == 1)

    print("\n==== " + ("ALL PASSED" if ok else "FAILED") + " ====")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
