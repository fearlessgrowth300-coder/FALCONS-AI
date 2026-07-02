"""End-to-end pipeline proof using the local Ollama model (no external key)."""
import os, sys, time

# Point the engine at local Ollama (OpenAI-compatible) before importing config.
os.environ["LLM_BASE_URL"] = "http://127.0.0.1:11434/v1"
os.environ["LLM_MODEL"] = "qwen2.5-coder:7b"
os.environ["LLM_API_KEY"] = "ollama"          # ignored by Ollama, just non-empty
os.environ["LLM_MAX_TOKENS"] = "3000"
os.environ["LLM_TIMEOUT"] = "900"             # CPU is slow; allow 15 min/call

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from engine import pipeline  # noqa: E402

prompt = ("A simple counter app: a big number in the center, a + button to increase, "
          "a - button to decrease, and a reset button. Center everything, dark theme.")

start = time.time()
for ev in pipeline.run("e2e-counter", prompt, do_deploy=False):
    t = ev.get("t")
    el = "%6.0fs" % (time.time() - start)
    if t == "step":
        print(f"[{el}][{ev.get('state','').upper():6}] {ev.get('label')} -- {ev.get('detail','')}", flush=True)
    elif t == "result":
        print(f"[{el}] RESULT app={ev.get('app_name')} preview={ev.get('preview_url')} commit={ev.get('commit')}", flush=True)
    elif t == "error":
        print(f"[{el}] ERROR {ev.get('detail')}", flush=True)
        print((ev.get("log") or ev.get("trace") or "")[-800:], flush=True)
    elif t == "init":
        print(f"[{el}] project_id={ev.get('project_id')}", flush=True)
print("DONE in %.0fs" % (time.time() - start), flush=True)
