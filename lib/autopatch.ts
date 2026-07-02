// Tier 1 of the self-debug loop: deterministic, zero-token fixes for the
// mechanical crash bugs we keep seeing from the model. Runs before validation.

export interface PatchResult {
  html: string;
  patches: string[];
}

export function autoPatch(input: string): PatchResult {
  let html = input;
  const patches: string[] = [];

  // Wrong three.js addon import subpaths — a flat path throws at import time and
  // blanks the whole page. Loaders live under loaders/, controls under controls/.
  if (/three\/addons\/(GLTFLoader|RGBELoader|DRACOLoader|FBXLoader|OBJLoader|TextureLoader)\.js/.test(html)) {
    html = html.replace(
      /three\/addons\/(GLTFLoader|RGBELoader|DRACOLoader|FBXLoader|OBJLoader|TextureLoader)\.js/g,
      "three/addons/loaders/$1.js",
    );
    patches.push("Fixed loader import path → three/addons/loaders/…");
  }
  if (/three\/addons\/(OrbitControls|TrackballControls|TransformControls)\.js/.test(html)) {
    html = html.replace(
      /three\/addons\/(OrbitControls|TrackballControls|TransformControls)\.js/g,
      "three/addons/controls/$1.js",
    );
    patches.push("Fixed controls import path → three/addons/controls/…");
  }

  // Recurring hallucination: a bogus `X.prototype.constructor.call(this, …)` line
  // (usually before a valid `new OrbitControls(...)`) throws "Class constructor
  // cannot be invoked without 'new'". The real construction is the next line.
  if (/^\s*\w+\.prototype\.constructor\.call\([^;]*\);?\s*$/m.test(html)) {
    html = html.replace(/^\s*\w+\.prototype\.constructor\.call\([^;]*\);?\s*$/gm, "");
    patches.push("Removed invalid .prototype.constructor.call(...) line");
  }

  // Pure-black clear color is banned (kills depth). Nudge to the obsidian base.
  if (/setClearColor\(\s*0x000000/.test(html)) {
    html = html.replace(/setClearColor\(\s*0x000000/g, "setClearColor(0x08080C");
    patches.push("Replaced pure-black clear color with 0x08080C");
  }

  // Stray markdown code fences that slipped past extraction.
  if (/```/.test(html)) {
    html = html.replace(/```(?:html)?/gi, "").replace(/```/g, "");
    patches.push("Stripped stray code fences");
  }

  return { html, patches };
}
