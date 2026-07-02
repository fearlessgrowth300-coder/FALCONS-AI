// Offline proof of the self-debug analyzers (Tiers 1 & 2) — no API tokens used.
// Runs the REAL validate() + autoPatch() against a known-broken page and a good one.
import { readFileSync } from "node:fs";
import { validate } from "../lib/validate.ts";
import { autoPatch } from "../lib/autopatch.ts";

function report(label: string, file: string) {
  const html = readFileSync(file, "utf-8");
  console.log(`\n=== ${label} (${file}) ===`);
  const before = validate(html);
  console.log(`Issues BEFORE auto-patch: ${before.length}`);
  before.forEach((i) => console.log(`  ✗ ${i}`));
  const { html: patched, patches } = autoPatch(html);
  console.log(`Auto-patches applied: ${patches.length}`);
  patches.forEach((p) => console.log(`  🔧 ${p}`));
  const after = validate(patched);
  console.log(`Issues AFTER auto-patch: ${after.length}`);
  after.forEach((i) => console.log(`  ⚠ ${i}`));
}

report("BROKEN output", "test4.html");
report("GOOD output", "test5.html");
