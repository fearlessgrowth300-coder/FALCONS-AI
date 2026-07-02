// Proof of Tier 2.5: run the REAL runCheck() against a deliberately broken page
// (throws at import) and a known-good page.
import { readFileSync } from "node:fs";
import { runCheck } from "../lib/runcheck.ts";

const BROKEN = `<!DOCTYPE html><html><head>
<script type="importmap">{"imports":{"three":"https://esm.sh/three@0.160.0"}}<\/script>
</head><body>
<script type="module">
  import * as THREE from 'three/addons/NotARealLoader.js'; // 404 -> module error
  const x = undefinedThing.boom();                          // would also throw
<\/script>
</body></html>`;

async function main() {
  console.log("=== BROKEN page ===");
  const b = await runCheck(BROKEN);
  console.log("ok:", b.ok, "skipped:", b.skipped);
  b.errors.forEach((e) => console.log("  ✗", e));

  console.log("\n=== GOOD page (test6.html) ===");
  const g = await runCheck(readFileSync("test6.html", "utf-8"));
  console.log("ok:", g.ok, "skipped:", g.skipped);
  g.errors.forEach((e) => console.log("  ✗", e));

  process.exit(0);
}
main();
