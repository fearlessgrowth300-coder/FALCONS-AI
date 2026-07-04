"""Proves the 7-point visual checklist with real Playwright, using HTML fixtures
each crafted to fail exactly one check (plus a 'good' page that passes all 7)."""
import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

from engine import visualqa  # noqa: E402

SPEC = {"business_name": "Glow Skin Studio", "industry": "skincare"}
VP = '<meta name="viewport" content="width=device-width, initial-scale=1">'
CTA = '<a href="#" style="display:inline-block;background:#6F4E37;color:#fff;padding:14px 28px;font-size:18px;border-radius:10px">Book a consultation</a>'

def doc(body, head=VP, bg="#FAF8F4", color="#1C1712"):
    return f'<!doctype html><html><head><meta charset="utf-8">{head}</head><body style="background:{bg};color:{color};font-family:sans-serif;font-size:17px;margin:0;padding:24px">{body}</body></html>'

RICH = ('<h1 style="font-size:44px">Glow Skin Studio</h1>'
        '<p>Premium skincare consultations for women with dry skin. Book your session today.</p>'
        '<p>Clean formulas, dermatologist tested, cruelty free.</p>'
        '<ul><li>Facials</li><li>Consultations</li><li>Products</li></ul>')

FIXTURES = {
    # passes all 7
    "good.html": doc(RICH + f'<div>{CTA}</div><a href="#">Learn more</a>'),
    # 1 blank
    "blank.html": doc("", ),
    # 2 layout broken (desktop overflow)
    "overflow.html": doc(RICH + CTA + '<div style="width:3000px;height:40px;background:#eee">wide</div>'),
    # 3 & 6 no buttons / no CTA
    "nocta.html": doc(RICH),
    # 4 text unreadable (dark on dark)
    "lowcontrast.html": doc(RICH + CTA, bg="#0c0c0c", color="#171717"),
    # 5 mobile overflow only (fine on desktop)
    "mobileoverflow.html": doc(RICH + CTA + '<div style="width:1000px;height:40px;background:#eee">semi-wide</div>'),
    # 7 off-business
    "offbiz.html": doc('<h1 style="font-size:44px">Joe\'s Auto Repair</h1>'
                       '<p>Fast brake, oil change and engine service for your car and truck.</p>'
                       '<p>Trusted mechanics, honest pricing.</p>'
                       '<a href="#" style="display:inline-block;background:#245;color:#fff;padding:14px 28px;font-size:18px">Call now</a>'),
}

ok_all = True
def check(name, cond, extra=""):
    global ok_all
    print(("  [PASS] " if cond else "  [FAIL] ") + name + (f"  {extra}" if extra else ""))
    ok_all = ok_all and cond


def cget(verdict, name):
    for c in verdict.get("checks", []):
        if c["name"] == name:
            return c["ok"]
    return None


def main():
    tmp = Path(tempfile.mkdtemp(prefix="checklist-"))
    for fn, html in FIXTURES.items():
        (tmp / fn).write_text(html, encoding="utf-8")

    with visualqa.start_preview(tmp) as pv:
        def judge(fn, shot=None, shot_m=None):
            m = visualqa.capture(pv.url + fn, shot, shot_m)
            return visualqa.heuristic_judge(m, SPEC), m

        print("[good] passes all 7 + captures screenshots")
        sd, sm = tmp / "good-d.png", tmp / "good-m.png"
        v, _ = judge("good.html", sd, sm)
        names = [c["name"] for c in v["checks"]]
        check("has all 7 checks", len(v["checks"]) == 7, str(names))
        check("good page passes overall", v["ok"] is True, f"score={v['score']} issues={v['issues']}")
        check("desktop screenshot written", sd.is_file() and sd.stat().st_size > 2000)
        check("mobile screenshot written", sm.is_file() and sm.stat().st_size > 2000)

        print("\n[blank] -> 'not_blank' fails")
        v, _ = judge("blank.html")
        check("not_blank == False", cget(v, "not_blank") is False)

        print("\n[overflow] -> 'layout_ok' fails")
        v, _ = judge("overflow.html")
        check("layout_ok == False", cget(v, "layout_ok") is False)

        print("\n[nocta] -> 'buttons_visible' and 'cta_clear' fail")
        v, _ = judge("nocta.html")
        check("buttons_visible == False", cget(v, "buttons_visible") is False)
        check("cta_clear == False", cget(v, "cta_clear") is False)

        print("\n[lowcontrast] -> 'text_readable' fails")
        v, _ = judge("lowcontrast.html")
        check("text_readable == False", cget(v, "text_readable") is False)

        print("\n[mobileoverflow] -> 'mobile_ok' fails but 'layout_ok' passes")
        v, _ = judge("mobileoverflow.html")
        check("mobile_ok == False", cget(v, "mobile_ok") is False)
        check("layout_ok == True (desktop fine)", cget(v, "layout_ok") is True)

        print("\n[offbiz] -> 'matches_business' fails")
        v, _ = judge("offbiz.html")
        check("matches_business == False", cget(v, "matches_business") is False)
        check("but cta_clear True (has Call now)", cget(v, "cta_clear") is True)

    print("\n==== " + ("ALL PASSED" if ok_all else "FAILED") + " ====")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
