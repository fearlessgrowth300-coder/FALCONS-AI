# 🦅 FalconForge

Prompt → live 3D website generator. Type what you want, and Claude generates a
cinematic Three.js + GSAP page that previews instantly in the browser.

This is the **foundation (MVP)** of the Legacy Falcons development platform. It is
the first of several phases — see the roadmap at the bottom.

## How it works

```
You type a prompt
      ↓
/api/generate  → Claude (claude-opus-4-8) with a hardcoded 3D system prompt
      ↓
A single self-contained HTML doc (Three.js + GSAP via CDN import map)
      ↓
Rendered live in an <iframe>, downloadable as .html
```

The "always think in 3D" behavior lives in `lib/systemPrompt.ts` — that system
prompt is what makes the platform 3D-first instead of generating flat templates.

## Setup

1. Install dependencies:
   ```
   npm install
   ```
2. Add your Anthropic API key:
   - Copy `.env.local.example` to `.env.local`
   - Paste your key from https://console.anthropic.com/settings/keys
3. Run it:
   ```
   npm run dev
   ```
4. Open http://localhost:3000

## Tech

- Next.js (App Router) + TypeScript dashboard
- `@anthropic-ai/sdk` orchestrator (streaming, adaptive thinking, effort: high)
- Three.js + GSAP/ScrollTrigger injected into every generated project
- Instant in-browser preview via `<iframe srcDoc>` (no build step for output)

## Roadmap

- **Phase 1 (this repo):** prompt → live 3D site + download. ✅
- **Phase 2:** real React Three Fiber projects + WebContainers sandbox;
  the agentic self-debug loop (Plan → Write → Run → Debug → Iterate).
- **Phase 3:** Python/PyTorch text→3D mesh generation; WASM visual-edit mode;
  GitHub push + Vercel deploy + Supabase auto-provisioning on Publish.
