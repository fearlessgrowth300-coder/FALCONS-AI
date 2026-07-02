"""Central config. Reuses the existing FalconForge .env.local (Groq key etc.)."""
import os
from pathlib import Path
from dotenv import load_dotenv

ENGINE_DIR = Path(__file__).resolve().parent
ROOT_DIR = ENGINE_DIR.parent  # falconforge/

# Load the existing .env.local so we reuse the same Groq key the Next.js app uses.
load_dotenv(ROOT_DIR / ".env.local")
load_dotenv(ENGINE_DIR / ".env", override=False)

TEMPLATE_DIR = ENGINE_DIR / "template"
WORKSPACES_DIR = ENGINE_DIR / "workspaces"
WORKSPACES_DIR.mkdir(exist_ok=True)

# LLM — any OpenAI-compatible provider (Groq, OpenRouter, OpenAI, Together,
# Cerebras, local Ollama, ...). New generic LLM_* vars take precedence; the old
# GROQ_* vars remain as fallback so existing .env.local keeps working.
def _env(name, default=""):
    return os.getenv(name) or default

# Choose the provider as a COHERENT GROUP. If LLM_API_KEY is set we use the LLM_*
# trio (base/model/key); otherwise fall back to the legacy GROQ_* trio. This
# prevents mixing e.g. OpenAI's URL with a Groq key.
if os.getenv("LLM_API_KEY"):
    LLM_API_KEY = os.getenv("LLM_API_KEY")
    LLM_BASE_URL = _env("LLM_BASE_URL", "https://api.openai.com/v1")
    LLM_MODEL = _env("LLM_MODEL", "gpt-4o-mini")
else:
    LLM_API_KEY = _env("GROQ_API_KEY")
    LLM_BASE_URL = _env("GROQ_BASE_URL", "https://api.groq.com/openai/v1")
    LLM_MODEL = _env("GROQ_MODEL", "llama-3.3-70b-versatile")

LLM_MAX_TOKENS = int(_env("LLM_MAX_TOKENS", _env("GROQ_MAX_TOKENS", "8000")))
LLM_TIMEOUT = float(_env("LLM_TIMEOUT", "120"))

# Backwards-compatible aliases (some modules still read GROQ_*)
GROQ_API_KEY = LLM_API_KEY
GROQ_MODEL = LLM_MODEL
GROQ_BASE_URL = LLM_BASE_URL
GROQ_MAX_TOKENS = LLM_MAX_TOKENS

# Pipeline knobs
MAX_DEBUG_ITERATIONS = int(os.getenv("MAX_DEBUG_ITERATIONS", "3"))

# Step 3 — Supabase (optional; graceful if absent)
SUPABASE_URL = os.getenv("SUPABASE_URL", "")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY", "")

# Step 5 — Vercel deploy (optional; graceful if absent)
VERCEL_TOKEN = os.getenv("VERCEL_TOKEN", "")
VERCEL_TEAM_ID = os.getenv("VERCEL_TEAM_ID", "")
