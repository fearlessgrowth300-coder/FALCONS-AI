"""FalconForge Engine — FastAPI backend + built-in dashboard.

Run:  python -m uvicorn engine.main:app --reload --port 8000
(from the falconforge/ directory)
"""
import json
import mimetypes
import uuid
from pathlib import Path
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse, HTMLResponse, Response, JSONResponse

from . import pipeline, sandbox, vcs, config, store

app = FastAPI(title="FalconForge Engine")


@app.get("/api/health")
def health():
    return {
        "ok": True,
        "model": config.GROQ_MODEL,
        "groq_key": bool(config.GROQ_API_KEY),
        "supabase": bool(config.SUPABASE_URL and config.SUPABASE_SERVICE_KEY),
        "vercel": bool(config.VERCEL_TOKEN),
    }


@app.post("/api/generate")
async def generate(req: Request):
    body = await req.json()
    prompt = (body.get("prompt") or "").strip()
    project_id = body.get("project_id") or ("proj-" + uuid.uuid4().hex[:10])
    do_deploy = bool(body.get("deploy"))
    user_email = (body.get("email") or "").strip() or None

    if not prompt:
        return JSONResponse({"error": "prompt is required"}, status_code=400)

    def stream():
        # tell the client the project id up front
        yield json.dumps({"t": "init", "project_id": project_id}) + "\n"
        for event in pipeline.run(project_id, prompt, do_deploy=do_deploy, user_email=user_email):
            yield json.dumps(event) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson")


@app.get("/api/history/{project_id}")
def history(project_id: str):
    return {"project_id": project_id, "history": vcs.history(project_id)}


# ---- Supabase-backed platform data ----------------------------------------

@app.get("/api/db/projects")
def db_projects(email: str = None):
    if not store.enabled():
        return {"enabled": False, "projects": []}
    return {"enabled": True, "projects": store.list_projects(user_email=email)}


@app.get("/api/db/generations/{project_id}")
def db_generations(project_id: str):
    if not store.enabled():
        return {"enabled": False, "generations": []}
    return {"enabled": True, "generations": store.list_generations(project_id)}


@app.get("/api/projects")
def projects():
    out = []
    for d in config.WORKSPACES_DIR.iterdir():
        if d.is_dir():
            out.append({"project_id": d.name, "history": vcs.history(d.name)[:1]})
    return {"projects": out}


@app.get("/preview/{project_id}/{file_path:path}")
def preview(project_id: str, file_path: str):
    ws = sandbox.workspace_path(project_id)
    dist = ws / "dist"
    if not file_path or file_path.endswith("/"):
        file_path += "index.html"
    target = (dist / file_path).resolve()
    # prevent path escape
    if not str(target).startswith(str(dist.resolve())):
        return Response("forbidden", status_code=403)
    if not target.is_file():
        return Response("not found", status_code=404)
    ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
    return Response(target.read_bytes(), media_type=ctype)


@app.get("/", response_class=HTMLResponse)
def dashboard():
    return DASHBOARD_HTML


DASHBOARD_HTML = """<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FalconForge</title>
<style>
:root{--bg:#0a0a0f;--panel:#12121a;--line:#23232f;--txt:#e6e6f0;--mut:#8a8aa0;--acc:#7c5cff;--ok:#38d39f;--err:#ff5c7c}
*{box-sizing:border-box}body{margin:0;font:14px/1.5 ui-sans-serif,system-ui,Segoe UI,Roboto;background:var(--bg);color:var(--txt);height:100vh;overflow:hidden}
#app{display:grid;grid-template-columns:420px 1fr;height:100vh}
.left{border-right:1px solid var(--line);display:flex;flex-direction:column;min-height:0}
.brand{padding:16px 18px;border-bottom:1px solid var(--line);font-weight:700;letter-spacing:.3px}
.brand b{background:linear-gradient(90deg,#7c5cff,#38d39f);-webkit-background-clip:text;background-clip:text;color:transparent}
.brand small{display:block;color:var(--mut);font-weight:400;font-size:11px}
.feed{flex:1;overflow:auto;padding:16px}
.msg{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 14px;margin-bottom:12px}
.msg.user{background:#1a1830;border-color:#332e55}
.step{display:flex;gap:9px;align-items:flex-start;padding:4px 0;color:var(--mut)}
.step .dot{width:16px;height:16px;border-radius:50%;border:2px solid var(--line);flex:none;margin-top:2px}
.step.active .dot{border-color:var(--acc);border-top-color:transparent;animation:spin .8s linear infinite}
.step.done .dot{border-color:var(--ok);background:var(--ok)}
.step.error .dot{border-color:var(--err);background:var(--err)}
.step.done,.step.active{color:var(--txt)}
.step .detail{color:var(--mut);font-size:12px}
@keyframes spin{to{transform:rotate(360deg)}}
.result{border-color:#2b4;background:#12201a}
.result a{color:var(--ok)}
.composer{border-top:1px solid var(--line);padding:12px;display:flex;gap:8px}
textarea{flex:1;resize:none;background:var(--panel);border:1px solid var(--line);color:var(--txt);border-radius:10px;padding:10px;font:inherit;height:52px}
button{background:var(--acc);color:#fff;border:0;border-radius:10px;padding:0 16px;font-weight:600;cursor:pointer}
button:disabled{opacity:.5;cursor:default}
.opt{display:flex;gap:6px;align-items:center;padding:0 12px 10px;color:var(--mut);font-size:12px}
.right{display:flex;flex-direction:column;min-height:0}
.bar{height:44px;border-bottom:1px solid var(--line);display:flex;align-items:center;gap:8px;padding:0 12px;color:var(--mut);font-size:12px}
.bar .dots span{width:11px;height:11px;border-radius:50%;display:inline-block;margin-right:5px;background:#333}
.url{flex:1;background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:4px 10px;color:var(--mut);overflow:hidden;white-space:nowrap}
iframe{flex:1;border:0;background:#fff}
.empty{flex:1;display:grid;place-items:center;color:var(--mut);text-align:center}
.chips{margin-top:10px}.chip{display:inline-block;background:var(--panel);border:1px solid var(--line);border-radius:20px;padding:4px 11px;margin:3px;cursor:pointer;font-size:12px}
</style></head><body>
<div id="app">
  <div class="left">
    <div class="brand"><b>FalconForge</b><small>prompt → real React app → live</small>
      <input id="email" type="email" placeholder="your email (saves your projects)"
        style="margin-top:8px;width:100%;background:#12121a;border:1px solid #23232f;color:#e6e6f0;border-radius:8px;padding:6px 9px;font:inherit;font-size:12px">
    </div>
    <div class="feed" id="feed">
      <div class="msg">Describe the app you want to build. I'll write the React + Tailwind code,
      build it in a sandbox, auto-fix errors, commit to git, and (optionally) deploy.
      <div class="chips">
        <span class="chip">A todo app where I can add and check off tasks</span>
        <span class="chip">A landing page for a coffee brand</span>
        <span class="chip">A pomodoro timer with start/pause/reset</span>
      </div></div>
    </div>
    <div class="opt"><label><input type="checkbox" id="deploy"> Publish to Vercel after build</label></div>
    <div class="composer">
      <textarea id="prompt" placeholder="Build me a..."></textarea>
      <button id="go">Generate</button>
    </div>
  </div>
  <div class="right">
    <div class="bar"><span class="dots"><span></span><span></span><span></span></span>
      <div class="url" id="url">preview</div></div>
    <div class="empty" id="empty">Your app preview will appear here.</div>
    <iframe id="frame" style="display:none"></iframe>
  </div>
</div>
<script>
let projectId=null;
const feed=document.getElementById('feed'),promptEl=document.getElementById('prompt'),
 go=document.getElementById('go'),frame=document.getElementById('frame'),
 empty=document.getElementById('empty'),urlEl=document.getElementById('url');

document.querySelectorAll('.chip').forEach(c=>c.onclick=()=>{promptEl.value=c.textContent;});

function el(h){const d=document.createElement('div');d.innerHTML=h.trim();return d.firstChild;}
function stepEl(s){let e=document.getElementById('step-'+s.id);
 if(!e){e=el('<div class="step" id="step-'+s.id+'"><div class="dot"></div><div><div class="lbl"></div><div class="detail"></div></div></div>');
 curSteps.appendChild(e);}
 e.className='step '+(s.state||'');e.querySelector('.lbl').textContent=s.label;
 e.querySelector('.detail').textContent=s.detail||'';}
let curSteps;

go.onclick=async()=>{
 const prompt=promptEl.value.trim();if(!prompt)return;
 go.disabled=true;promptEl.value='';
 feed.appendChild(el('<div class="msg user">'+prompt.replace(/</g,'&lt;')+'</div>'));
 const wrap=el('<div class="msg"></div>');curSteps=wrap;feed.appendChild(wrap);feed.scrollTop=feed.scrollHeight;
 try{
  const res=await fetch('/api/generate',{method:'POST',headers:{'Content-Type':'application/json'},
   body:JSON.stringify({prompt,project_id:projectId,deploy:document.getElementById('deploy').checked,email:document.getElementById('email').value.trim()})});
  const reader=res.body.getReader();const dec=new TextDecoder();let buf='';
  while(true){const{done,value}=await reader.read();if(done)break;
   buf+=dec.decode(value,{stream:true});let i;
   while((i=buf.indexOf('\\n'))>=0){const line=buf.slice(0,i);buf=buf.slice(i+1);
    if(!line.trim())continue;const ev=JSON.parse(line);handle(ev);}}
 }catch(e){curSteps.appendChild(el('<div class="detail" style="color:#ff5c7c">'+e+'</div>'));}
 go.disabled=false;feed.scrollTop=feed.scrollHeight;
};

function handle(ev){
 if(ev.t==='init'){projectId=ev.project_id;}
 else if(ev.t==='step'){stepEl(ev);}
 else if(ev.t==='result'){
   const dep=ev.deploy&&ev.deploy.ok?'<div>🌐 Live: <a href="'+ev.deploy.url+'" target="_blank">'+ev.deploy.url+'</a></div>':'';
   const db=ev.database?'<div>🗄️ DB: '+(ev.database.summary||'')+' — '+ev.database.detail+'</div>':'';
   const commit=ev.commit&&ev.commit.hash?'<div>💾 git '+ev.commit.hash+'</div>':'';
   curSteps.appendChild(el('<div class="result msg"><b>✓ '+(ev.app_name||'app')+'</b><div>'+(ev.summary||'')+'</div>'+commit+db+dep+'</div>'));
   const u=ev.preview_url;frame.src=u;frame.style.display='block';empty.style.display='none';
   urlEl.textContent=location.origin+u.split('?')[0];
 }
 else if(ev.t==='error'){
   curSteps.appendChild(el('<div class="detail" style="color:#ff5c7c">✗ '+(ev.detail||'error')+'</div>'));
 }
 feed.scrollTop=feed.scrollHeight;
}
promptEl.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();go.click();}});
</script></body></html>"""
