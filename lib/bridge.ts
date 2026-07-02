// The universal "edit bridge" injected into every generated page. It lets the
// dashboard tweak the live scene via postMessage and applies baked-in values on a
// published/downloaded page. Works on any page that set
// window.__forge = { scene, camera, renderer, model }.

export const EDIT_BRIDGE = `<script>(function(){
  // Find the main 3D object even if the page named it something other than "model".
  function pickModel(f){
    if(f.model) return f.model;
    for(var k in f){ var v=f[k];
      if(v&&v.rotation&&v.scale&&typeof v.scale.setScalar==='function') return v; }
    return null;
  }
  function apply(s){
    var f=window.__forge; if(!f||!s) return;
    var m=pickModel(f);
    if(m){
      if(f.__s0==null) f.__s0=(m.scale&&m.scale.x)||1;
      if(s.scale!=null&&m.scale&&m.scale.setScalar) m.scale.setScalar(f.__s0*s.scale);
      if(s.rotY!=null&&m.rotation) m.rotation.y=s.rotY;
    }
    if(f.camera&&f.camera.position){
      if(f.__z0==null) f.__z0=f.camera.position.z||5;
      if(s.zoom!=null){ f.camera.position.z=f.__z0/s.zoom; f.camera.updateProjectionMatrix&&f.camera.updateProjectionMatrix(); }
    }
    if(s.bg){ try{f.renderer&&f.renderer.setClearColor&&f.renderer.setClearColor(s.bg);}catch(e){}
              try{f.scene&&f.scene.background&&f.scene.background.set&&f.scene.background.set(s.bg);}catch(e){} }
    if(s.spin!=null) window.__forgeSpin=s.spin;
  }
  window.__forgeApply=apply;
  window.addEventListener('message',function(e){var d=e.data||{};if(d&&d.type==='forge-edit')apply(d.payload||{});});
  var t=setInterval(function(){ if(window.__forge){ if(window.__forgeBaked)apply(window.__forgeBaked); clearInterval(t);} },120);
  setTimeout(function(){clearInterval(t);},8000);
})();</script>`;

export function injectBridge(html: string): string {
  if (html.includes("</body>")) return html.replace("</body>", EDIT_BRIDGE + "</body>");
  if (html.includes("</html>")) return html.replace("</html>", EDIT_BRIDGE + "</html>");
  return html + EDIT_BRIDGE;
}
