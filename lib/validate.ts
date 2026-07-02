// Tier 2 of the self-debug loop: detect semantic problems a regex can't safely
// auto-fix. Each returned string is a concrete, model-actionable instruction —
// these get fed back to the model in the repair step.

export function validate(html: string): string[] {
  const issues: string[] = [];
  const h = html;
  const trimmed = h.trim();

  if (!/^<!DOCTYPE html>/i.test(trimmed)) {
    issues.push("The document must start with <!DOCTYPE html>.");
  }
  if (!/<\/html>\s*$/i.test(trimmed)) {
    issues.push("The document is truncated — it must end with a closing </html> tag.");
  }
  if (!/<script\s+type=["']module["']/.test(h)) {
    issues.push('Missing <script type="module"> — required for the ES module imports.');
  }
  if (!/new THREE\.WebGLRenderer/.test(h)) {
    issues.push("No THREE.WebGLRenderer — there is no working Three.js scene.");
  }

  // Wrong addon import subpaths (after auto-patch, anything left is real).
  if (/three\/addons\/[A-Za-z]+\.js/.test(h)) {
    issues.push("A three addon is imported from a flat path; it must be under loaders/ or controls/ (e.g. three/addons/loaders/GLTFLoader.js).");
  }

  // Scroll mechanics
  if (/\.eventTarget\b/.test(h)) {
    issues.push("Remove scrollTrigger.eventTarget — it is not a real GSAP API and does nothing. Use gsap.timeline({ scrollTrigger: {…} }).");
  }
  if (!/gsap\.timeline|scrollTrigger/i.test(h)) {
    issues.push("No GSAP ScrollTrigger animation — add a scrubbed gsap.timeline tied to scroll.");
  }

  // Lighting + materials (the invisible-object class of bug)
  if (!/(AmbientLight|DirectionalLight|PointLight|SpotLight)/.test(h)) {
    issues.push("No lights in the scene — lit materials will render black. Add the cinematic light rig.");
  }
  if (!/(MeshStandardMaterial|MeshPhysicalMaterial)/.test(h)) {
    issues.push("No lit material (MeshStandardMaterial/MeshPhysicalMaterial). The hero product must use one — never MeshBasicMaterial.");
  }

  // Asset pitfalls in this sandboxed-iframe runtime
  if (/load\(\s*["']\.?\/?assets\//.test(h)) {
    issues.push("Loads from a local ./assets/ path that does not exist here (404 → blank). Build a detailed composite model instead.");
  }
  if (/raw\.githubusercontent|github\.com/.test(h)) {
    issues.push("Loads a model from GitHub, which is CORS-blocked in the sandbox. Build a detailed composite model instead.");
  }

  // Render hygiene
  if (/setClearColor\(\s*0x000000/.test(h)) {
    issues.push("Pure-black clear color — use a dark desaturated tone like 0x08080C.");
  }
  if (!/requestAnimationFrame/.test(h)) {
    issues.push("No requestAnimationFrame render loop.");
  }
  if (!/addEventListener\(\s*["']resize["']/.test(h)) {
    issues.push("No window resize handler — the canvas will distort on resize.");
  }

  // Content quality
  if (/\bSection\s*\d\b/.test(h) || /lorem ipsum/i.test(h)) {
    issues.push("Replace placeholder text (e.g. 'Section 1' / lorem ipsum) with real on-brand copy.");
  }

  return issues;
}
