"""Next.js + Tailwind code generator.

Turns a structured spec (from engine/spec.py) into a clean, multi-component
Next.js App-Router site that follows the codegen rules:
  - clean components (one per section)      - responsive design
  - real sales-page structure               - strong CTA
  - no broken imports / no extra packages    - placeholder images (self-contained)
  - premium look                             - builds with `next build`

Only next + react + tailwind are used. Copy is derived deterministically from the
spec; a model can later refine wording, but this guarantees a building premium page.
"""
import re

# --------------------------------------------------------------------------- #
# Colors / theme
# --------------------------------------------------------------------------- #
COLOR_HEX = {
    "cream": "#F5EFE6", "ivory": "#FBF8F1", "beige": "#EDE4D3", "sand": "#E7D8C9",
    "linen": "#FAF6EF", "white": "#FFFFFF", "off-white": "#F7F7F4",
    "brown": "#6F4E37", "chocolate": "#4A2E22", "gold": "#C9A227", "amber": "#F59E0B",
    "black": "#0A0A0A", "charcoal": "#1F2430", "dark": "#0B0B12", "navy": "#16233F",
    "midnight": "#0C1022", "slate": "#334155",
    "green": "#2E7D32", "emerald": "#10B981", "lime": "#A3E635", "teal": "#14B8A6",
    "blue": "#2563EB", "electric blue": "#2563EB", "indigo": "#4F46E5", "violet": "#7C3AED",
    "purple": "#7C5CFF", "red": "#DC2626", "pink": "#EC4899", "blush": "#F6C9C9",
    "orange": "#F97316",
}
LIGHT_NEUTRALS = {"cream", "ivory", "beige", "sand", "linen", "white", "off-white"}
STRONG_DARKS = {"black", "charcoal", "dark", "navy", "midnight"}


def _hex(name: str):
    n = (name or "").strip().lower()
    if n.startswith("#"):
        return name
    return COLOR_HEX.get(n)


def resolve_theme(spec: dict) -> dict:
    colors = spec.get("style", {}).get("colors", []) or []
    names = [c.strip().lower() for c in colors]
    is_light = any(n in LIGHT_NEUTRALS for n in names) and not any(n in STRONG_DARKS for n in names)

    vivid = [
        _hex(c) for c in colors
        if c.strip().lower() not in LIGHT_NEUTRALS
        and c.strip().lower() not in {"black", "white"}
        and _hex(c)
    ]
    primary = vivid[0] if vivid else "#7C5CFF"
    accent = vivid[1] if len(vivid) > 1 else primary

    if is_light:
        light_hex = next((_hex(c) for c in colors if c.strip().lower() in LIGHT_NEUTRALS and _hex(c)), "#FAF8F4")
        return {"bg": light_hex, "surface": "#FFFFFF", "text": "#1C1712", "muted": "#6B6257",
                "primary": primary, "accent": accent, "border": "#E7DECF", "isLight": True}
    dark_hex = next((_hex(c) for c in colors if c.strip().lower() in STRONG_DARKS and _hex(c)), "#0B0B12")
    return {"bg": dark_hex, "surface": "#151521", "text": "#F5F4F7", "muted": "#A1A1B0",
            "primary": primary, "accent": accent, "border": "#262636", "isLight": False}


# --------------------------------------------------------------------------- #
# Text helpers
# --------------------------------------------------------------------------- #
def _jsx(s: str) -> str:
    """Make a string safe as JSX text (no raw braces / angle brackets)."""
    return (
        str(s)
        .replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        .replace("{", "&#123;").replace("}", "&#125;")
    )


def _cap(s: str) -> str:
    s = (s or "").strip()
    return s[0].upper() + s[1:] if s else s


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (name or "site").lower()).strip("-") or "site"


# --------------------------------------------------------------------------- #
# Static files (theme + placeholder)
# --------------------------------------------------------------------------- #
def _theme_ts(theme: dict) -> str:
    entries = ",\n  ".join(f'{k}: {v!r}' if isinstance(v, bool) else f'{k}: "{v}"' for k, v in theme.items())
    # booleans need JS lowercase
    ts = "export const theme = {\n  " + entries + ",\n} as const;\n"
    return ts.replace("True", "true").replace("False", "false")


_PLACEHOLDER = '''import { theme } from "./theme";

// Self-contained placeholder image (no external URLs). Swap for real images later.
export default function Placeholder({
  label = "Image",
  rounded = "rounded-2xl",
  className = "",
}: {
  label?: string;
  rounded?: string;
  className?: string;
}) {
  return (
    <div
      className={`grid place-items-center ${rounded} ${className}`}
      style={{
        background: `linear-gradient(135deg, ${theme.primary}22, ${theme.accent}33)`,
        border: `1px solid ${theme.border}`,
        minHeight: 160,
      }}
    >
      <span className="text-xs uppercase tracking-widest" style={{ color: theme.muted }}>
        {label}
      </span>
    </div>
  );
}
'''


# --------------------------------------------------------------------------- #
# Section components (token templates -> filled per spec)
# --------------------------------------------------------------------------- #
_NAV = '''import { theme } from "./theme";

export default function Nav() {
  return (
    <header className="sticky top-0 z-30 backdrop-blur"
      style={{ background: `${theme.bg}cc`, borderBottom: `1px solid ${theme.border}` }}>
      <nav className="max-w-6xl mx-auto px-6 h-16 flex items-center justify-between">
        <span className="font-bold tracking-tight" style={{ color: theme.text }}>__BUSINESS__</span>
        <a href="#cta" className="hidden sm:inline-block px-5 py-2 rounded-full font-semibold text-sm"
           style={{ background: theme.primary, color: "#fff" }}>__CTA_SHORT__</a>
      </nav>
    </header>
  );
}
'''

_HERO = '''import { theme } from "./theme";
import Placeholder from "./Placeholder";

export default function Hero() {
  return (
    <section className="max-w-6xl mx-auto px-6 pt-20 pb-16 grid lg:grid-cols-2 gap-12 items-center">
      <div>
        <div className="inline-block mb-5 px-3 py-1 rounded-full text-xs font-medium"
             style={{ background: `${theme.primary}1f`, color: theme.primary }}>__TAGLINE__</div>
        <h1 className="text-4xl sm:text-6xl font-extrabold tracking-tight leading-[1.05]"
            style={{ color: theme.text }}>__HEADLINE__</h1>
        <p className="mt-6 text-lg max-w-xl" style={{ color: theme.muted }}>__SUBHEAD__</p>
        <div className="mt-8 flex flex-wrap gap-3">
          <a href="#cta" className="px-7 py-3 rounded-xl font-semibold"
             style={{ background: theme.primary, color: "#fff" }}>__CTA_PRIMARY__</a>
          <a href="#pricing" className="px-7 py-3 rounded-xl font-semibold border"
             style={{ borderColor: theme.border, color: theme.text }}>See pricing</a>
        </div>
      </div>
      <Placeholder label="Hero visual" className="h-72 lg:h-96" />
    </section>
  );
}
'''

_PROBLEM = '''import { theme } from "./theme";

export default function Problem() {
  const points = [__POINTS__];
  return (
    <section className="max-w-5xl mx-auto px-6 py-16">
      <h2 className="text-3xl font-bold text-center" style={{ color: theme.text }}>__HEADING__</h2>
      <p className="text-center mt-3 max-w-2xl mx-auto" style={{ color: theme.muted }}>__BODY__</p>
      <div className="grid sm:grid-cols-3 gap-4 mt-10">
        {points.map((p) => (
          <div key={p} className="rounded-2xl p-6" style={{ background: theme.surface, border: `1px solid ${theme.border}` }}>
            <p style={{ color: theme.text }}>{p}</p>
          </div>
        ))}
      </div>
    </section>
  );
}
'''

_SOLUTION = '''import { theme } from "./theme";
import Placeholder from "./Placeholder";

export default function Solution() {
  return (
    <section className="max-w-6xl mx-auto px-6 py-16 grid lg:grid-cols-2 gap-12 items-center">
      <Placeholder label="How it works" className="h-72 order-last lg:order-first" />
      <div>
        <h2 className="text-3xl font-bold" style={{ color: theme.text }}>__HEADING__</h2>
        <p className="mt-4" style={{ color: theme.muted }}>__BODY__</p>
        <ul className="mt-6 space-y-3">
          {[__STEPS__].map((s) => (
            <li key={s} className="flex gap-3" style={{ color: theme.text }}>
              <span className="mt-1 w-5 h-5 rounded-full grid place-items-center text-[11px] text-white"
                    style={{ background: theme.primary }}>&#10003;</span>
              <span>{s}</span>
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
'''

_BENEFITS = '''import { theme } from "./theme";

export default function Benefits() {
  const items = [__ITEMS__];
  return (
    <section className="max-w-6xl mx-auto px-6 py-16">
      <h2 className="text-3xl font-bold text-center" style={{ color: theme.text }}>__HEADING__</h2>
      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-5 mt-10">
        {items.map((it) => (
          <div key={it} className="rounded-2xl p-6" style={{ background: theme.surface, border: `1px solid ${theme.border}` }}>
            <div className="w-10 h-10 rounded-lg mb-4" style={{ background: theme.primary }} />
            <h3 className="font-semibold" style={{ color: theme.text }}>{it}</h3>
            <p className="text-sm mt-2" style={{ color: theme.muted }}>Designed around __AUDIENCE__.</p>
          </div>
        ))}
      </div>
    </section>
  );
}
'''

_SOCIAL = '''import { theme } from "./theme";
import Placeholder from "./Placeholder";

export default function SocialProof() {
  const quotes = [__QUOTES__];
  return (
    <section className="max-w-6xl mx-auto px-6 py-16">
      <h2 className="text-3xl font-bold text-center" style={{ color: theme.text }}>__HEADING__</h2>
      <div className="grid md:grid-cols-3 gap-5 mt-10">
        {quotes.map((q, i) => (
          <div key={i} className="rounded-2xl p-6" style={{ background: theme.surface, border: `1px solid ${theme.border}` }}>
            <div className="flex items-center gap-3">
              <Placeholder label="" rounded="rounded-full" className="w-12 h-12" />
              <div><p className="font-semibold" style={{ color: theme.text }}>Happy client</p>
                <p className="text-xs" style={{ color: theme.muted }}>Verified</p></div>
            </div>
            <p className="mt-4" style={{ color: theme.text }}>{q}</p>
          </div>
        ))}
      </div>
    </section>
  );
}
'''

_PRICING = '''import { theme } from "./theme";

export default function Pricing() {
  const tiers = [__TIERS__];
  return (
    <section id="pricing" className="max-w-6xl mx-auto px-6 py-16">
      <h2 className="text-3xl font-bold text-center" style={{ color: theme.text }}>__HEADING__</h2>
      <div className="grid md:grid-cols-3 gap-5 mt-10">
        {tiers.map((t, i) => (
          <div key={t.name} className="rounded-2xl p-7 flex flex-col"
               style={{ background: theme.surface, border: `1px solid ${i === 1 ? theme.primary : theme.border}` }}>
            <h3 className="font-semibold" style={{ color: theme.text }}>{t.name}</h3>
            <p className="text-3xl font-extrabold mt-2" style={{ color: theme.text }}>{t.price}</p>
            <ul className="mt-5 space-y-2 flex-1">
              {t.features.map((f) => (
                <li key={f} className="text-sm" style={{ color: theme.muted }}>&#10003; {f}</li>
              ))}
            </ul>
            <a href="#cta" className="mt-6 text-center px-5 py-2.5 rounded-xl font-semibold"
               style={{ background: i === 1 ? theme.primary : "transparent", color: i === 1 ? "#fff" : theme.text,
                        border: `1px solid ${theme.primary}` }}>Choose</a>
          </div>
        ))}
      </div>
    </section>
  );
}
'''

_FAQ = '''import { theme } from "./theme";

export default function FAQ() {
  const faqs = [__FAQS__];
  return (
    <section className="max-w-3xl mx-auto px-6 py-16">
      <h2 className="text-3xl font-bold text-center" style={{ color: theme.text }}>__HEADING__</h2>
      <div className="mt-8 space-y-3">
        {faqs.map((f) => (
          <details key={f.q} className="rounded-xl p-5" style={{ background: theme.surface, border: `1px solid ${theme.border}` }}>
            <summary className="font-semibold cursor-pointer" style={{ color: theme.text }}>{f.q}</summary>
            <p className="mt-3" style={{ color: theme.muted }}>{f.a}</p>
          </details>
        ))}
      </div>
    </section>
  );
}
'''

_CTA = '''import { theme } from "./theme";

export default function CTA() {
  return (
    <section id="cta" className="max-w-6xl mx-auto px-6 py-20">
      <div className="rounded-3xl p-10 sm:p-16 text-center"
           style={{ background: `linear-gradient(135deg, ${theme.primary}, ${theme.accent})` }}>
        <h2 className="text-3xl sm:text-4xl font-extrabold text-white">__HEADING__</h2>
        <p className="mt-4 text-white/90 max-w-xl mx-auto">__BODY__</p>
        <a href="#" className="inline-block mt-8 px-8 py-3.5 rounded-xl font-bold bg-white"
           style={{ color: theme.primary }}>__CTA_PRIMARY__</a>
      </div>
    </section>
  );
}
'''

_FOOTER = '''import { theme } from "./theme";

export default function Footer() {
  return (
    <footer className="py-10 text-center text-sm" style={{ color: theme.muted, borderTop: `1px solid ${theme.border}` }}>
      &copy; __YEAR__ __BUSINESS__. All rights reserved.
    </footer>
  );
}
'''

# section name (normalized) -> (component filename, template, section-id)
_SECTION_MAP = {
    "problem": ("Problem", _PROBLEM),
    "solution": ("Solution", _SOLUTION),
    "benefits": ("Benefits", _BENEFITS),
    "features": ("Benefits", _BENEFITS),
    "social proof": ("SocialProof", _SOCIAL),
    "testimonials": ("SocialProof", _SOCIAL),
    "pricing": ("Pricing", _PRICING),
    "faq": ("FAQ", _FAQ),
}


def _arr(items) -> str:
    return ", ".join('"' + _jsx(i).replace('"', "'") + '"' for i in items)


def _fill(template: str, **tokens) -> str:
    out = template
    for k, v in tokens.items():
        out = out.replace("__" + k + "__", v)
    return out


def generate_files(spec: dict) -> dict:
    """Return {relative_path: content} for the whole generated site."""
    import datetime

    theme = resolve_theme(spec)
    business = spec.get("business_name", "Your Brand")
    industry = spec.get("industry", "business")
    audience = spec.get("target_audience", "your customers")
    goal = spec.get("goal", "grow your business")
    features = spec.get("features", []) or ["Great service", "Clear pricing", "Fast results"]
    sections = spec.get("sections", []) or ["Hero", "Benefits", "Pricing", "FAQ", "CTA"]

    cta_short = "Book now" if "book" in goal or "consult" in goal else ("Buy now" if "sell" in goal else "Get started")
    files: dict = {}

    files["components/theme.ts"] = _theme_ts(theme)
    files["components/Placeholder.tsx"] = _PLACEHOLDER
    files["components/Nav.tsx"] = _fill(_NAV, BUSINESS=_jsx(business), CTA_SHORT=_jsx(cta_short))
    files["components/Hero.tsx"] = _fill(
        _HERO,
        TAGLINE=_jsx(_cap(spec.get("style", {}).get("tone", "premium"))),
        HEADLINE=_jsx(business),
        SUBHEAD=_jsx(f"{_cap(goal)} — built for {audience}."),
        CTA_PRIMARY=_jsx(cta_short),
    )
    files["components/Footer.tsx"] = _fill(_FOOTER, YEAR=str(datetime.date.today().year), BUSINESS=_jsx(business))

    # Build the body from the spec's section list (in order), de-duplicating.
    body_components = ["Nav", "Hero"]
    emitted = set()
    for name in sections:
        key = name.strip().lower()
        if key in ("hero", "cta", "about", "contact", "gallery"):
            continue
        mapping = _SECTION_MAP.get(key)
        if not mapping:
            continue
        comp, template = mapping
        if comp in emitted:
            continue
        emitted.add(comp)
        files[f"components/{comp}.tsx"] = _render_section(comp, template, spec, theme, business, audience, features)
        body_components.append(comp)

    # Always finish with a strong CTA + footer.
    files["components/CTA.tsx"] = _fill(
        _CTA,
        HEADING=_jsx(f"Ready to get started with {business}?"),
        BODY=_jsx(f"{_cap(goal)}. Join {audience} who already trust {business}."),
        CTA_PRIMARY=_jsx(cta_short),
    )
    body_components.append("CTA")
    body_components.append("Footer")

    files["app/layout.tsx"] = _layout(business, goal)
    files["app/page.tsx"] = _page(body_components, theme)
    return files


# Typography/spacing polish appended to globals.css for a "more luxury" pass.
LUXURY_CSS = """
/* luxury-pass */
:root { --font-display: ui-serif, Georgia, "Times New Roman", serif; }
h1, h2, h3 { font-family: var(--font-display); letter-spacing: -0.02em; }
body { letter-spacing: 0.01em; line-height: 1.65; }
section, header, footer { transition: background-color .3s ease; }
"""


def luxury_theme(spec: dict) -> dict:
    """A richer, higher-contrast take on the spec's palette (colors + CTA accent)."""
    theme = dict(resolve_theme(spec))
    theme["accent"] = "#C9A227"  # gold accent -> CTA gradient reads more premium
    if theme["isLight"]:
        theme["text"] = "#14100B"      # deeper text for contrast
        theme["surface"] = "#FFFDF8"
        theme["border"] = "#E3D8C4"
    else:
        theme["bg"] = "#0A0910"        # deepen background
        theme["surface"] = "#14121C"
        theme["border"] = "#2A2740"
    return theme


def render_theme_ts(theme: dict) -> str:
    return _theme_ts(theme)


def render_section_component(spec: dict, section_key: str):
    """Render ONE section as (component_name, tsx_content), or None if unknown."""
    key = section_key.strip().lower()
    mapping = _SECTION_MAP.get(key)
    if not mapping:
        return None
    comp, template = mapping
    theme = resolve_theme(spec)
    business = spec.get("business_name", "Your Brand")
    audience = spec.get("target_audience", "your customers")
    features = spec.get("features", []) or ["Great service", "Clear pricing", "Fast results"]
    content = _render_section(comp, template, spec, theme, business, audience, features)
    return comp, content


def _render_section(comp, template, spec, theme, business, audience, features):
    if comp == "Problem":
        return _fill(template, HEADING=_jsx("The problem"),
                     BODY=_jsx(f"Most {audience} struggle to find a solution they can trust."),
                     POINTS=_arr(["Confusing options", "No clear guidance", "Wasted time and money"]))
    if comp == "Solution":
        return _fill(template, HEADING=_jsx(f"How {business} helps"),
                     BODY=_jsx(f"A simple, proven approach designed for {audience}."),
                     STEPS=_arr(["Tell us what you need", "We craft your plan", "You see real results"]))
    if comp == "Benefits":
        return _fill(template, HEADING=_jsx("Why choose us"),
                     AUDIENCE=_jsx(audience), ITEMS=_arr(features[:6]))
    if comp == "SocialProof":
        return _fill(template, HEADING=_jsx("Loved by our customers"),
                     QUOTES=_arr([
                         f"{business} completely changed the experience for me.",
                         "Professional, premium, and worth every penny.",
                         "I recommend them to everyone I know.",
                     ]))
    if comp == "Pricing":
        tiers = _pricing_tiers(features)
        return _fill(template, HEADING=_jsx("Simple, transparent pricing"), TIERS=tiers)
    if comp == "FAQ":
        return _fill(template, HEADING=_jsx("Frequently asked questions"), FAQS=_faqs(business))
    return _fill(template)


def _pricing_tiers(features) -> str:
    f = features or ["Core features"]
    base = [f[i % len(f)] for i in range(3)]
    tiers = [
        {"name": "Starter", "price": "$29", "features": [base[0], "Email support"]},
        {"name": "Pro", "price": "$79", "features": [base[0], base[1] if len(f) > 1 else base[0], "Priority support"]},
        {"name": "Premium", "price": "$149", "features": features[:4] or base},
    ]
    return ", ".join(
        "{ name: \"%s\", price: \"%s\", features: [%s] }" % (t["name"], t["price"], _arr(t["features"]))
        for t in tiers
    )


def _faqs(business) -> str:
    qa = [
        ("How do I get started?", f"Click any button on this page to reach out to {business} — it only takes a minute."),
        ("Is there a guarantee?", "Yes. We stand behind our work and want you fully satisfied."),
        ("How soon will I see results?", "Most customers see progress within their first few sessions."),
    ]
    return ", ".join('{ q: "%s", a: "%s" }' % (_jsx(q).replace('"', "'"), _jsx(a).replace('"', "'")) for q, a in qa)


def _layout(business, goal) -> str:
    return (
        'import type { Metadata } from "next";\n'
        'import "./globals.css";\n\n'
        "export const metadata: Metadata = {\n"
        f'  title: "{_jsx(business)}",\n'
        f'  description: "{_jsx(_cap(goal))}",\n'
        "};\n\n"
        "export default function RootLayout({ children }: { children: React.ReactNode }) {\n"
        '  return (\n    <html lang="en">\n      <body>{children}</body>\n    </html>\n  );\n}\n'
    )


def _page(components, theme) -> str:
    imports = "\n".join(f'import {c} from "@/components/{c}";' for c in components)
    rendered = "\n      ".join(f"<{c} />" for c in components)
    return (
        imports + "\n\n"
        "export default function Page() {\n"
        "  return (\n"
        f'    <main className="min-h-screen" style={{{{ background: "{theme["bg"]}", color: "{theme["text"]}" }}}}>\n'
        f"      {rendered}\n"
        "    </main>\n"
        "  );\n}\n"
    )
