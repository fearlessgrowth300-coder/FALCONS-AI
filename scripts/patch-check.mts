import { autoPatch } from "../lib/autopatch.ts";
const bad = `<script type="module">
camera.position.set(0,0,3);
OrbitControls.prototype.constructor.call(this, camera, renderer.domElement);
const controls = new OrbitControls(camera, renderer.domElement);
</script>`;
const { html, patches } = autoPatch(bad);
console.log("patches:", patches);
console.log("bad line still present:", html.includes("prototype.constructor.call"));
console.log("valid 'new OrbitControls' kept:", html.includes("new OrbitControls"));
