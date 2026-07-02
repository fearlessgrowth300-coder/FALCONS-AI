// Tier 2.5 of the self-debug loop: actually RUN the generated page in headless
// Chromium and report runtime failures that static analysis can't see —
// uncaught exceptions, failed ESM/CDN imports, and a missing WebGL context.
//
// Degrades gracefully: if the browser can't launch, it returns no errors and
// marks itself skipped, so the loop still works on static checks alone.

import type { Browser } from "playwright";

// Reuse one browser across requests — launching per request is too slow.
let browserPromise: Promise<Browser> | null = null;
async function getBrowser(): Promise<Browser> {
  if (!browserPromise) {
    const { chromium } = await import("playwright");
    browserPromise = chromium.launch({
      args: ["--no-sandbox", "--disable-dev-shm-usage"],
    });
  }
  return browserPromise;
}

export interface RunCheckResult {
  errors: string[];
  ok: boolean;
  skipped?: boolean;
}

export async function runCheck(
  html: string,
  opts: { timeoutMs?: number; settleMs?: number } = {},
): Promise<RunCheckResult> {
  const timeoutMs = opts.timeoutMs ?? 18000;
  const settleMs = opts.settleMs ?? 2000;

  let browser: Browser;
  try {
    browser = await getBrowser();
  } catch {
    return { errors: [], ok: true, skipped: true }; // can't run — don't block the loop
  }

  const ctx = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await ctx.newPage();

  const errors: string[] = [];
  const seen = new Set<string>();
  const add = (s: string) => {
    const k = s.slice(0, 160);
    if (!seen.has(k)) {
      seen.add(k);
      errors.push(s);
    }
  };

  page.on("pageerror", (e) => add(`Uncaught JS error: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error") add(`Console error: ${m.text()}`);
  });
  page.on("requestfailed", (r) => {
    const u = r.url();
    if (/esm\.sh|unpkg|jsdelivr|tailwindcss|cdnjs/.test(u)) {
      add(`Failed to load library: ${u} (${r.failure()?.errorText || "error"})`);
    }
  });

  let reachedIdle = false;
  try {
    await page.setContent(html, { waitUntil: "load", timeout: timeoutMs });
    try {
      await page.waitForLoadState("networkidle", { timeout: timeoutMs });
      reachedIdle = true;
    } catch {
      /* CDN slow / long-poll — proceed with what loaded */
    }
    await page.waitForTimeout(settleMs);

    // Only assert canvas/WebGL once modules have had a real chance to run.
    if (reachedIdle) {
      const gl = await page.evaluate(() => {
        const c = document.querySelector("canvas");
        if (!c) return "nocanvas";
        try {
          return c.getContext("webgl2") || c.getContext("webgl") ? "ok" : "noctx";
        } catch {
          return "noctx";
        }
      });
      if (gl === "nocanvas") add("No <canvas> was rendered — the 3D scene never initialized (a script error likely aborted it).");
      else if (gl === "noctx") add("WebGL context could not be created on the canvas.");
    }
  } catch (e) {
    add(`Page failed to load/run: ${e instanceof Error ? e.message : "timeout"}`);
  } finally {
    await ctx.close();
  }

  // Drop known-harmless noise so we don't trigger needless repairs.
  const filtered = errors
    .filter((e) => !/favicon/i.test(e))
    .filter((e) => !/cdn\.tailwindcss\.com should not be used in production/i.test(e))
    .slice(0, 5); // keep the repair prompt small

  return { errors: filtered, ok: filtered.length === 0 };
}
