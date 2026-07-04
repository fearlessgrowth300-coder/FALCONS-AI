// Screenshot + rich rendered-layout metrics for the 7-point visual QA.
// Usage: node capture.mjs <url> <desktop.png> <mobile.png>
// Prints JSON { ok, desktop, mobile } to stdout. Run from falconforge/ so the
// installed `playwright` + chromium resolve.
import { chromium } from "playwright";

const url = process.argv[2];
const outDesktop = process.argv[3];
const outMobile = process.argv[4];

// This function runs INSIDE the page. It measures everything the checklist needs.
const MEASURE = () => {
  const de = document.documentElement;
  const body = document.body;

  const parseRGB = (s) => {
    const m = (s || "").match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const p = m[1].split(",").map((x) => parseFloat(x));
    return { r: p[0], g: p[1], b: p[2], a: p[3] === undefined ? 1 : p[3] };
  };
  const lum = (c) => {
    const f = (v) => {
      v /= 255;
      return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4);
    };
    return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
  };
  const contrast = (a, b) => {
    const l1 = lum(a), l2 = lum(b);
    const hi = Math.max(l1, l2), lo = Math.min(l1, l2);
    return (hi + 0.05) / (lo + 0.05);
  };
  const effBg = (el) => {
    let e = el;
    while (e) {
      const bg = parseRGB(getComputedStyle(e).backgroundColor);
      if (bg && bg.a > 0) return bg;
      e = e.parentElement;
    }
    return { r: 255, g: 255, b: 255, a: 1 };
  };
  const visible = (el) => {
    const r = el.getBoundingClientRect();
    const st = getComputedStyle(el);
    return r.width > 2 && r.height > 2 && st.visibility !== "hidden" &&
      st.display !== "none" && st.opacity !== "0";
  };

  // Buttons / links
  const buttons = [];
  document.querySelectorAll("a, button, [role=button]").forEach((el) => {
    if (!visible(el)) return;
    const r = el.getBoundingClientRect();
    const st = getComputedStyle(el);
    buttons.push({
      text: (el.innerText || "").trim().slice(0, 40),
      w: Math.round(r.width), h: Math.round(r.height),
      fontSize: parseFloat(st.fontSize),
    });
  });

  // Primary CTA = an action-word button of reasonable size (largest wins)
  const ACTIONS = ["book", "buy", "get started", "start", "contact", "sign up", "signup",
    "subscribe", "order", "shop", "call", "join", "try", "learn more", "get quote",
    "reserve", "schedule", "download", "get a quote", "request"];
  let cta = null;
  for (const b of buttons) {
    const s = b.text.toLowerCase();
    if (ACTIONS.some((a) => s.includes(a)) && b.w >= 70 && b.h >= 28) {
      if (!cta || b.w * b.h > cta.w * cta.h) cta = { ...b };
    }
  }

  // Readability: sample visible text-bearing elements
  const textEls = [...document.querySelectorAll("h1,h2,h3,h4,h5,p,span,a,button,li,label")]
    .filter((el) => visible(el) &&
      [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim()))
    .slice(0, 150);
  let tiny = 0, bad = 0, sampled = 0, minRatio = 21;
  for (const el of textEls) {
    const st = getComputedStyle(el);
    const fs = parseFloat(st.fontSize);
    if (fs < 11) tiny++;
    const col = parseRGB(st.color);
    if (col) {
      const ratio = contrast(col, effBg(el));
      sampled++;
      if (ratio < 4.5) bad++;
      if (ratio < minRatio) minRatio = ratio;
    }
  }

  return {
    scrollWidth: de.scrollWidth, clientWidth: de.clientWidth, scrollHeight: de.scrollHeight,
    innerWidth: window.innerWidth,
    textLength: (body ? body.innerText : "").trim().length,
    visibleElements: [...document.querySelectorAll("body *")].filter(visible).length,
    buttons: buttons.length,
    buttonsList: buttons.slice(0, 12),
    cta,
    tinyText: tiny, badContrast: bad, sampled, minContrast: Math.round(minRatio * 10) / 10,
    pageText: (body ? body.innerText : "").replace(/\s+/g, " ").trim().slice(0, 2000),
    title: document.title || "",
  };
};

const browser = await chromium.launch();
try {
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } });
  await page.goto(url, { waitUntil: "networkidle", timeout: 30000 }).catch(() => {});
  await page.waitForTimeout(400);

  const desktop = await page.evaluate(MEASURE);
  if (outDesktop) await page.screenshot({ path: outDesktop, fullPage: true });

  await page.setViewportSize({ width: 390, height: 844 });
  await page.waitForTimeout(300);
  const mobile = await page.evaluate(MEASURE);
  if (outMobile) await page.screenshot({ path: outMobile, fullPage: true });

  process.stdout.write(JSON.stringify({ ok: true, desktop, mobile }));
} catch (e) {
  process.stdout.write(JSON.stringify({ ok: false, error: String(e).slice(0, 200) }));
} finally {
  await browser.close();
}
