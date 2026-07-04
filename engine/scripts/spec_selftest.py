"""Proves the spec-generation loop: schema-valid output, validation, and the
generate -> validate -> repair -> fill loop. No LLM key required (injects
scripted model responses)."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from engine import spec as S  # noqa: E402

PROMPT = "Build me a premium website for Glow Skin Studio, skincare for women with dry skin, to sell skincare consultation calls"

ok_all = True
def check(name, cond, extra=""):
    global ok_all
    print(("  [PASS] " if cond else "  [FAIL] ") + name + (f"  {extra}" if extra else ""))
    ok_all = ok_all and cond


def main():
    # 1) Heuristic baseline matches the target schema
    print("[1] Heuristic spec is schema-clean and business-aware")
    h = S.heuristic_spec(PROMPT)
    print(json.dumps(h, indent=2))
    check("no validation issues", S.validate_spec(h) == [])
    check("industry detected = skincare", h["industry"] == "skincare", h["industry"])
    check("business_name extracted", "Glow Skin" in h["business_name"], h["business_name"])
    check("goal = consultation", "consultation" in h["goal"], h["goal"])
    check("colors is a list", isinstance(h["style"]["colors"], list) and len(h["style"]["colors"]) >= 2)
    check("has pages + sections + features", all(len(h[k]) > 0 for k in ("pages", "sections", "features")))

    # 2) validate_spec catches a broken spec
    print("\n[2] Validator catches problems")
    bad = {"project_type": "banana", "business_name": "", "pages": [], "style": {"colors": "gold"}}
    issues = S.validate_spec(bad)
    print("    issues:", len(issues))
    check("reports multiple issues", len(issues) >= 5)
    check("flags bad project_type", any("project_type" in i for i in issues))
    check("flags empty business_name", any("business_name" in i for i in issues))
    check("flags style.colors type", any("colors" in i for i in issues))

    # 3) Repair loop: model returns junk, then partial, then loop fills -> clean
    print("\n[3] Loop repairs a bad model into a clean spec")
    responses = [
        "not json at all",                                   # attempt 1: junk
        {"business_name": "Glow Skin Studio", "industry": "skincare"},  # attempt 2: partial
    ]
    calls = {"n": 0}
    def flaky_llm(prompt, issues, attempt):
        calls["n"] += 1
        r = responses[min(attempt - 1, len(responses) - 1)]
        if isinstance(r, str):
            raise ValueError("model returned non-JSON")  # simulate parse failure
        return r
    events = []
    result = S.generate_spec(PROMPT, llm_fn=flaky_llm, max_attempts=3, on_event=events.append)
    print(json.dumps(result, indent=2))
    check("final spec is valid", S.validate_spec(result) == [])
    check("kept model's business_name", result["business_name"] == "Glow Skin Studio")
    check("filled missing goal/pages/sections from baseline",
          bool(result["goal"]) and len(result["pages"]) > 0 and len(result["sections"]) > 0)
    check("loop actually iterated (repair happened)", any(e["type"] == "repairing" for e in events) or any(e["type"] == "filled_from_baseline" for e in events))

    # 4) Model fully unavailable -> valid baseline spec, never crashes
    print("\n[4] No model available -> still returns a clean spec")
    def dead_llm(prompt, issues, attempt):
        raise RuntimeError("no api key / edge blocked")
    r2 = S.generate_spec(PROMPT, llm_fn=dead_llm, max_attempts=2)
    check("valid spec even with no working model", S.validate_spec(r2) == [])

    # 5) Clean model response is accepted immediately
    print("\n[5] A clean model spec is accepted")
    good = S.heuristic_spec(PROMPT)
    good["business_name"] = "Glow Skin Studio"
    r3 = S.generate_spec(PROMPT, llm_fn=lambda p, i, a: good, max_attempts=3)
    check("clean spec returned as-is", r3["business_name"] == "Glow Skin Studio" and S.validate_spec(r3) == [])

    print("\n==== " + ("ALL PASSED" if ok_all else "FAILED") + " ====")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
