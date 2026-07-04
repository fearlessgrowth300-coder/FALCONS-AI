"""The spec-generation loop.

Before any code is written, we turn the customer's plain prompt into a clean,
structured website spec. This is a LOOP: generate -> validate -> repair (feed the
validation errors back to the model) -> and finally fill any remaining gaps from a
deterministic baseline. It is guaranteed to return a schema-valid spec, even when
the model returns junk or no API key is configured.

Schema:
{
  "project_type": "landing_page" | "business_site" | "portfolio" | "ecommerce" | "blog",
  "business_name": str,
  "industry": str,
  "target_audience": str,
  "goal": str,
  "pages": [str, ...],
  "sections": [str, ...],
  "style": { "tone": str, "colors": [str, ...], "layout": str },
  "features": [str, ...]
}
"""
import re

# --------------------------------------------------------------------------- #
# Deterministic knowledge (drives the fallback + gap-filling)
# --------------------------------------------------------------------------- #
_INDUSTRIES = {
    "skincare": ["skincare", "skin", "beauty", "cosmetic", "facial", "spa", "glow"],
    "coffee": ["coffee", "cafe", "café", "espresso", "roaster"],
    "fitness": ["fitness", "gym", "workout", "trainer", "yoga", "pilates"],
    "restaurant": ["restaurant", "food", "menu", "dining", "bistro", "kitchen"],
    "real estate": ["real estate", "property", "realtor", "homes", "apartments"],
    "software": ["saas", "software", "app", "platform", "startup", "tech", "ai"],
    "agency": ["agency", "marketing", "branding", "consulting", "studio"],
    "fashion": ["fashion", "clothing", "apparel", "boutique", "wardrobe", "style"],
    "photography": ["photography", "photographer", "photo", "portfolio", "shoots"],
    "ecommerce": ["shop", "store", "ecommerce", "e-commerce", "products", "sell products"],
}

_PALETTES = {
    "skincare": {"tone": "premium, soft, clean", "colors": ["cream", "brown", "gold"], "layout": "modern landing page"},
    "coffee": {"tone": "warm, cozy, inviting", "colors": ["brown", "cream", "green"], "layout": "modern landing page"},
    "fitness": {"tone": "bold, energetic, motivating", "colors": ["black", "lime", "white"], "layout": "modern landing page"},
    "restaurant": {"tone": "appetizing, elegant, warm", "colors": ["charcoal", "gold", "cream"], "layout": "modern landing page"},
    "real estate": {"tone": "trustworthy, upscale, calm", "colors": ["navy", "white", "gold"], "layout": "modern landing page"},
    "software": {"tone": "modern, confident, techy", "colors": ["dark", "blue", "violet"], "layout": "modern landing page"},
    "agency": {"tone": "creative, bold, premium", "colors": ["black", "white", "electric blue"], "layout": "modern landing page"},
    "fashion": {"tone": "chic, minimal, editorial", "colors": ["black", "white", "blush"], "layout": "modern landing page"},
    "photography": {"tone": "minimal, elegant, visual", "colors": ["white", "charcoal", "sand"], "layout": "gallery-first"},
    "ecommerce": {"tone": "clean, trustworthy, vibrant", "colors": ["white", "indigo", "amber"], "layout": "product grid"},
    "general": {"tone": "modern, clean, professional", "colors": ["slate", "indigo", "white"], "layout": "modern landing page"},
}

_FEATURES = {
    "skincare": ["contact form", "WhatsApp button", "testimonial cards", "pricing cards", "booking button"],
    "coffee": ["contact form", "menu section", "location map", "opening hours"],
    "fitness": ["contact form", "class schedule", "pricing cards", "trainer profiles"],
    "restaurant": ["contact form", "menu section", "reservation button", "location map"],
    "real estate": ["contact form", "property listings", "enquiry form", "map"],
    "software": ["signup form", "pricing cards", "feature grid", "FAQ"],
    "agency": ["contact form", "portfolio grid", "testimonial cards", "services list"],
    "fashion": ["product grid", "lookbook gallery", "newsletter signup", "size guide"],
    "photography": ["gallery", "contact form", "booking button", "portfolio grid"],
    "ecommerce": ["product grid", "cart", "checkout button", "newsletter signup"],
    "general": ["contact form", "testimonial cards", "call-to-action button"],
}

_DEFAULT_SECTIONS = ["Hero", "Problem", "Solution", "Benefits", "Social proof", "Pricing", "FAQ", "CTA"]

_PAGES_BY_TYPE = {
    "landing_page": ["Home", "About", "Services", "Testimonials", "Contact"],
    "business_site": ["Home", "About", "Services", "Pricing", "Contact"],
    "portfolio": ["Home", "Work", "About", "Contact"],
    "ecommerce": ["Home", "Shop", "About", "Cart", "Contact"],
    "blog": ["Home", "Blog", "About", "Contact"],
}

PROJECT_TYPES = set(_PAGES_BY_TYPE.keys())
REQUIRED_STR = ["project_type", "business_name", "industry", "target_audience", "goal"]
REQUIRED_LIST = ["pages", "sections", "features"]


# --------------------------------------------------------------------------- #
# Heuristics
# --------------------------------------------------------------------------- #
def _title(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().title()


def _detect_industry(text: str) -> str:
    t = text.lower()
    for name, kws in _INDUSTRIES.items():
        if any(k in t for k in kws):
            return name
    return "general"


def _detect_project_type(text: str) -> str:
    t = text.lower()
    if any(k in t for k in ["shop", "store", "ecommerce", "e-commerce", "sell products", "products"]):
        return "ecommerce"
    if any(k in t for k in ["portfolio", "showcase my work", "photographer"]):
        return "portfolio"
    if any(k in t for k in ["blog", "articles", "news"]):
        return "blog"
    if any(k in t for k in ["landing", "one page", "campaign", "consultation", "leads"]):
        return "landing_page"
    return "landing_page"


def _extract_business_name(text: str, industry: str) -> str:
    m = re.search(r"(?:for|called|named)\s+(?:a\s+|an\s+|my\s+)?([A-Za-z0-9'&][A-Za-z0-9'&\- ]{1,38})", text)
    if m:
        # stop at a connector word
        raw = re.split(r"\b(?:that|which|to|for|with|,|\.|-)\b", m.group(1))[0]
        name = _title(raw)
        if len(name) >= 2:
            return name[:40]
    # brand-ish two/three word capitalised phrase
    caps = re.findall(r"\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){0,2})\b", text)
    if caps:
        return caps[0][:40]
    return f"{industry.title()} Co"


def _extract_audience(text: str, industry: str) -> str:
    m = re.search(r"\bfor\s+([a-z][a-z\s]{3,50})", text.lower())
    if m:
        aud = m.group(1).strip()
        aud = re.split(r"\b(?:to|and want|that|who want|,)\b", aud)[0].strip()
        if len(aud) > 3 and not any(k in aud for k in _INDUSTRIES.get(industry, [])):
            return aud[:60]
    defaults = {
        "skincare": "people who want healthy, glowing skin",
        "coffee": "local coffee lovers",
        "fitness": "people wanting to get fit",
        "software": "modern teams and businesses",
        "photography": "couples and brands booking shoots",
    }
    return defaults.get(industry, "customers looking for a trusted provider")


def _detect_goal(text: str) -> str:
    t = text.lower()
    if any(k in t for k in ["book", "consultation", "appointment", "call"]):
        return "book consultation calls and appointments"
    if any(k in t for k in ["sell", "buy", "shop", "purchase", "product"]):
        return "sell products online"
    if any(k in t for k in ["signup", "sign up", "subscribe", "trial", "leads", "waitlist"]):
        return "capture signups and leads"
    if any(k in t for k in ["showcase", "portfolio", "gallery"]):
        return "showcase work and win new clients"
    return "generate leads and inquiries"


def heuristic_spec(prompt: str) -> dict:
    """A guaranteed-valid spec derived deterministically from the prompt."""
    text = (prompt or "").strip() or "A modern business website."
    industry = _detect_industry(text)
    ptype = _detect_project_type(text)
    return {
        "project_type": ptype,
        "business_name": _extract_business_name(text, industry),
        "industry": industry,
        "target_audience": _extract_audience(text, industry),
        "goal": _detect_goal(text),
        "pages": list(_PAGES_BY_TYPE.get(ptype, _PAGES_BY_TYPE["landing_page"])),
        "sections": list(_DEFAULT_SECTIONS),
        "style": dict(_PALETTES.get(industry, _PALETTES["general"])),
        "features": list(_FEATURES.get(industry, _FEATURES["general"])),
    }


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #
def validate_spec(spec) -> list:
    """Return a list of human-readable problems. Empty list == clean spec."""
    issues = []
    if not isinstance(spec, dict):
        return ["Spec is not an object."]

    for key in REQUIRED_STR:
        val = spec.get(key)
        if not isinstance(val, str) or not val.strip():
            issues.append(f"'{key}' must be a non-empty string.")

    if spec.get("project_type") not in PROJECT_TYPES:
        issues.append(f"'project_type' must be one of {sorted(PROJECT_TYPES)}.")

    for key in REQUIRED_LIST:
        val = spec.get(key)
        if not isinstance(val, list) or len(val) == 0 or not all(isinstance(x, str) and x.strip() for x in val):
            issues.append(f"'{key}' must be a non-empty list of strings.")

    style = spec.get("style")
    if not isinstance(style, dict):
        issues.append("'style' must be an object with tone, colors, layout.")
    else:
        if not isinstance(style.get("tone"), str) or not style.get("tone", "").strip():
            issues.append("'style.tone' must be a non-empty string.")
        colors = style.get("colors")
        if not isinstance(colors, list) or len(colors) == 0 or not all(isinstance(c, str) and c.strip() for c in colors):
            issues.append("'style.colors' must be a non-empty list of strings.")
        if not isinstance(style.get("layout"), str) or not style.get("layout", "").strip():
            issues.append("'style.layout' must be a non-empty string.")

    return issues


# --------------------------------------------------------------------------- #
# Gap-filling / normalization
# --------------------------------------------------------------------------- #
def _merge_fill(spec, baseline) -> dict:
    """Fill any missing/invalid field on `spec` from `baseline`, returning a clean spec."""
    out = dict(spec) if isinstance(spec, dict) else {}

    for key in REQUIRED_STR:
        if not isinstance(out.get(key), str) or not out.get(key, "").strip():
            out[key] = baseline[key]
    if out.get("project_type") not in PROJECT_TYPES:
        out["project_type"] = baseline["project_type"]

    for key in REQUIRED_LIST:
        val = out.get(key)
        if not isinstance(val, list) or not [x for x in (val or []) if isinstance(x, str) and x.strip()]:
            out[key] = list(baseline[key])
        else:
            out[key] = [x.strip() for x in val if isinstance(x, str) and x.strip()]

    style = out.get("style") if isinstance(out.get("style"), dict) else {}
    bstyle = baseline["style"]
    tone = style.get("tone")
    colors = style.get("colors")
    layout = style.get("layout")
    out["style"] = {
        "tone": tone.strip() if isinstance(tone, str) and tone.strip() else bstyle["tone"],
        "colors": [c.strip() for c in colors if isinstance(c, str) and c.strip()]
        if isinstance(colors, list) and any(isinstance(c, str) and c.strip() for c in colors)
        else list(bstyle["colors"]),
        "layout": layout.strip() if isinstance(layout, str) and layout.strip() else bstyle["layout"],
    }

    # keep only known keys, in a stable order
    ordered = {}
    for k in ["project_type", "business_name", "industry", "target_audience", "goal", "pages", "sections", "style", "features"]:
        ordered[k] = out[k]
    return ordered


# --------------------------------------------------------------------------- #
# The loop
# --------------------------------------------------------------------------- #
_SPEC_SYSTEM = """You are a website strategist. Turn the customer's request into a
clean, structured website spec. Return STRICT JSON with EXACTLY these keys:
project_type (one of landing_page|business_site|portfolio|ecommerce|blog),
business_name, industry, target_audience, goal,
pages (array of page names), sections (array of section names),
style { tone, colors (array), layout }, features (array).
No prose, no markdown fences. Return ONLY the JSON object."""


def _default_llm(prompt: str, issues, attempt: int):
    from . import llm
    user = f"CUSTOMER REQUEST:\n{prompt}"
    if issues:
        user += "\n\nYour previous spec had these problems — fix them and return the full corrected JSON:\n- " + "\n- ".join(issues)
    return llm.chat_json(
        [{"role": "system", "content": _SPEC_SYSTEM}, {"role": "user", "content": user}],
        max_tokens=1200,
        temperature=0.3,
    )


def generate_spec(prompt: str, llm_fn=_default_llm, max_attempts: int = 3, on_event=None) -> dict:
    """Generate -> validate -> repair loop. Always returns a schema-valid spec."""
    baseline = heuristic_spec(prompt)

    def emit(**e):
        if on_event:
            on_event(e)

    best = None
    issues = None
    for attempt in range(1, max_attempts + 1):
        emit(type="attempt", attempt=attempt, max=max_attempts)
        try:
            candidate = llm_fn(prompt, issues, attempt)
        except Exception as ex:  # noqa: BLE001 — model/network hiccup
            emit(type="model_error", detail=str(ex)[:160])
            candidate = None

        if not isinstance(candidate, dict):
            issues = ["The response was not a valid JSON object."]
            emit(type="invalid", issues=issues)
            continue

        best = candidate
        problems = validate_spec(candidate)
        if not problems:
            emit(type="clean", attempt=attempt)
            return _merge_fill(candidate, baseline)  # normalize even when clean

        issues = problems
        emit(type="repairing", issues=problems)

    # Out of attempts (or no model): fill whatever we have from the baseline.
    emit(type="filled_from_baseline")
    return _merge_fill(best or {}, baseline)
