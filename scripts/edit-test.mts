// Proof the visual-edit bridge actually drives the scene. Uses the REAL EDIT_BRIDGE
// against a fake window.__forge, fires a 'forge-edit' message, and reads the result.
import { chromium } from "playwright";
import { EDIT_BRIDGE } from "../lib/bridge.ts";

const PAGE = `<!DOCTYPE html><html><body>
<script>
  window.__forge = {
    model: { rotation:{y:0}, scale:{x:1, setScalar:function(v){this.x=v;}} },
    camera: { position:{z:6}, updateProjectionMatrix:function(){} },
    renderer: { setClearColor:function(c){ window.__clear=c; } },
    scene: { background:{ set:function(c){ window.__bg=c; } } }
  };
<\/script>
${EDIT_BRIDGE}
</body></html>`;

const main = async () => {
  const b = await chromium.launch();
  const p = await b.newPage();
  await p.setContent(PAGE, { waitUntil: "load" });
  await p.waitForTimeout(300);

  const before = await p.evaluate(() => ({
    rotY: window.__forge.model.rotation.y,
    scale: window.__forge.model.scale.x,
    z: window.__forge.camera.position.z,
  }));

  // Simulate the dashboard slider message.
  await p.evaluate(() => {
    window.postMessage(
      { type: "forge-edit", payload: { rotY: 1.5, scale: 2, zoom: 2, spin: 0, bg: "#0055ff" } },
      "*",
    );
  });
  await p.waitForTimeout(200);

  const after = await p.evaluate(() => ({
    rotY: window.__forge.model.rotation.y,
    scale: window.__forge.model.scale.x,
    z: window.__forge.camera.position.z,
    clear: window.__clear,
    bg: window.__bg,
    spin: window.__forgeSpin,
  }));

  console.log("BEFORE:", before);
  console.log("AFTER: ", after);
  const ok =
    after.rotY === 1.5 && after.scale === 2 && after.z === 3 && after.clear === "#0055ff" && after.spin === 0;
  console.log(ok ? "\n✅ Visual edit bridge works (rotation, scale, zoom, bg, spin all applied)" : "\n❌ Mismatch");
  await b.close();
  process.exit(ok ? 0 : 1);
};
main();
