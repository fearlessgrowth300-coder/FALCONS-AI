"""Proves version control: checkpoint per generate/edit, history listing, and
restore to a previous version. Git-only (no build) so it's fast."""
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from engine import spec as S                    # noqa: E402
from engine.nextgen import site, generator      # noqa: E402
from engine import history                        # noqa: E402

ok_all = True
def check(name, cond, extra=""):
    global ok_all
    print(("  [PASS] " if cond else "  [FAIL] ") + name + (f"  {extra}" if extra else ""))
    ok_all = ok_all and cond


def main():
    pid = "history-test"
    ws = site.create_workspace(pid)
    spec = S.heuristic_spec("Glow Skin Studio skincare consultations")
    site._write_files(ws, generator.generate_files(spec))  # noqa: SLF001

    # Checkpoint 1: the generated site
    c1 = history.checkpoint(pid, "Generate: Glow Skin Studio")
    check("checkpoint 1 committed", c1["ok"] and c1["hash"], str(c1))
    v1 = (ws / "app" / "page.tsx").read_text(encoding="utf-8")

    # Simulate an edit, then checkpoint 2
    (ws / "app" / "page.tsx").write_text(v1 + "\n// edited\n", encoding="utf-8")
    c2 = history.checkpoint(pid, "Edit: make it more luxury")
    check("checkpoint 2 committed", c2["ok"] and c2["hash"], str(c2))
    check("the two checkpoints differ", c1["hash"] != c2["hash"])

    # History lists both, newest first
    h = history.history(pid)
    print("  history:", [(x["hash"], x["message"]) for x in h])
    check("history has 2 checkpoints", len(h) == 2)
    check("newest is the edit", h[0]["message"].startswith("Edit:"))
    check("oldest is the generate", h[1]["message"].startswith("Generate:"))

    # node_modules / .next are NOT tracked
    import subprocess
    tracked = subprocess.run(["git", "ls-files"], cwd=str(ws), capture_output=True, text=True).stdout
    check("node_modules not committed", "node_modules/" not in tracked and "node_modules\\" not in tracked)
    check("committed real source (page.tsx tracked)", "app/page.tsx" in tracked)

    # Restore to checkpoint 1 -> the edit is undone
    r = history.restore(pid, c1["hash"])
    check("restore succeeded", r["ok"], str(r))
    restored = (ws / "app" / "page.tsx").read_text(encoding="utf-8")
    check("file reverted to version 1", restored == v1 and "// edited" not in restored)

    print("\n==== " + ("ALL PASSED" if ok_all else "FAILED") + " ====")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
