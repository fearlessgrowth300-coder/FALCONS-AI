import { NextRequest } from "next/server";
import { SYSTEM_PROMPT } from "@/lib/systemPrompt";
import { autoPatch } from "@/lib/autopatch";
import { validate } from "@/lib/validate";
import { runCheck } from "@/lib/runcheck";
import { injectBridge } from "@/lib/bridge";

export const runtime = "nodejs";
export const maxDuration = 300;

const GROQ_API_KEY = process.env.GROQ_API_KEY;
const GROQ_MODEL = process.env.GROQ_MODEL || "llama-3.3-70b-versatile";
const GROQ_MAX_TOKENS = Number(process.env.GROQ_MAX_TOKENS || 9000);

const OLLAMA_HOST = process.env.OLLAMA_HOST || "http://127.0.0.1:11434";
const OLLAMA_MODEL = process.env.OLLAMA_MODEL || "qwen2.5-coder:7b";
const NUM_PREDICT = Number(process.env.OLLAMA_NUM_PREDICT || 9000);

const MAX_REPAIR = Number(process.env.MAX_REPAIR_ITERATIONS || 2);
const ENABLE_RUN_CHECK = process.env.ENABLE_RUN_CHECK !== "false";

type Msg = { role: "system" | "user" | "assistant"; content: string };

const REPAIR_SYSTEM =
  "You fix bugs in a single self-contained Three.js + GSAP HTML page. " +
  "Return ONLY the complete corrected HTML document, starting with <!DOCTYPE html> " +
  "and ending with </html>. No markdown, no commentary. Fix every listed problem " +
  "and change nothing else.";

function extractHtml(text: string): string {
  const fence = text.match(/```(?:html)?\s*([\s\S]*?)```/i);
  const body = fence ? fence[1] : text;
  const start = body.indexOf("<!DOCTYPE");
  return (start >= 0 ? body.slice(start) : body).trim();
}

async function chat(messages: Msg[]): Promise<string> {
  if (GROQ_API_KEY) {
    const res = await fetch("https://api.groq.com/openai/v1/chat/completions", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${GROQ_API_KEY}`,
      },
      body: JSON.stringify({
        model: GROQ_MODEL,
        temperature: 0.85,
        max_tokens: GROQ_MAX_TOKENS,
        messages,
      }),
    });
    if (!res.ok) throw new Error(`Groq error (${res.status}): ${(await res.text()).slice(0, 200)}`);
    const data = await res.json();
    return data?.choices?.[0]?.message?.content ?? "";
  }
  const res = await fetch(`${OLLAMA_HOST}/api/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      model: OLLAMA_MODEL,
      stream: true,
      messages,
      options: { temperature: 0.8, num_predict: NUM_PREDICT, num_ctx: 16384 },
    }),
  });
  if (!res.ok || !res.body) throw new Error(`Ollama error (${res.status}). Is it running?`);
  const reader = res.body.getReader();
  const decoder = new TextDecoder();
  let buf = "";
  let text = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += decoder.decode(value, { stream: true });
    let nl: number;
    while ((nl = buf.indexOf("\n")) >= 0) {
      const line = buf.slice(0, nl).trim();
      buf = buf.slice(nl + 1);
      if (!line) continue;
      try {
        const obj = JSON.parse(line);
        if (obj.message?.content) text += obj.message.content;
      } catch {
        /* ignore */
      }
    }
  }
  return text;
}

export async function POST(req: NextRequest) {
  let prompt: string;
  try {
    ({ prompt } = await req.json());
  } catch {
    return new Response(JSON.stringify({ t: "error", error: "Invalid request body." }) + "\n", {
      status: 400,
      headers: { "Content-Type": "application/x-ndjson" },
    });
  }
  if (!prompt || typeof prompt !== "string") {
    return new Response(JSON.stringify({ t: "error", error: "A prompt is required." }) + "\n", {
      status: 400,
      headers: { "Content-Type": "application/x-ndjson" },
    });
  }

  const provider = GROQ_API_KEY ? "groq" : "ollama";
  const encoder = new TextEncoder();

  const stream = new ReadableStream({
    async start(controller) {
      const send = (obj: unknown) => controller.enqueue(encoder.encode(JSON.stringify(obj) + "\n"));
      // Emit a step in 'active' state, return a function to mark it done.
      const step = (id: string, label: string) => {
        send({ t: "step", id, label, state: "active" });
        return (detail?: string, doneLabel?: string) =>
          send({ t: "step", id, label: doneLabel || label, state: "done", detail });
      };

      const debug: { pass: number; patches: string[]; issues: string[] }[] = [];

      try {
        // Plan + write (the model call)
        const doneGen = step("generate", "Designing the 3D scene & writing code");
        const raw = await chat([
          { role: "system", content: SYSTEM_PROMPT },
          { role: "user", content: prompt },
        ]);
        doneGen(undefined, "Designed the 3D scene & wrote the code");

        // Auto-patch
        const doneLibs = step("autopatch", "Wiring Three.js + GSAP and auto-fixing");
        let { html, patches } = autoPatch(extractHtml(raw));
        doneLibs(patches.length ? patches.join("; ") : "no fixes needed");

        // Validate
        const doneVal = step("validate", "Validating the code");
        let issues = validate(html);
        doneVal(issues.length ? `${issues.length} issue(s) found` : "passed static checks");

        // Headless run check
        if (ENABLE_RUN_CHECK) {
          const doneRun = step("runcheck", "Running the page in a headless browser");
          try {
            const r = await runCheck(html);
            for (const e of r.errors) issues.push(`[runtime] ${e}`);
            doneRun(r.errors.length ? `${r.errors.length} runtime error(s)` : "ran with no errors");
          } catch {
            doneRun("run check skipped");
          }
        }
        debug.push({ pass: 0, patches, issues: [...issues] });

        // Repair loop
        let pass = 0;
        while (issues.length > 0 && pass < MAX_REPAIR) {
          pass++;
          const doneRep = step(`repair${pass}`, `Debugging & repairing (pass ${pass})`);
          const repairUser =
            `This generated page has these problems:\n` +
            issues.map((i) => `- ${i}`).join("\n") +
            `\n\nReturn the COMPLETE corrected HTML document, fixing ALL of them.\n\n` +
            `--- CURRENT HTML ---\n${html}`;
          try {
            const fixed = await chat([
              { role: "system", content: REPAIR_SYSTEM },
              { role: "user", content: repairUser },
            ]);
            const next = extractHtml(fixed);
            if (next.includes("<")) {
              ({ html, patches } = autoPatch(next));
              issues = validate(html);
              if (ENABLE_RUN_CHECK) {
                try {
                  const r = await runCheck(html);
                  for (const e of r.errors) issues.push(`[runtime] ${e}`);
                } catch {
                  /* ignore */
                }
              }
            }
            doneRep(issues.length ? `${issues.length} issue(s) remain` : "all issues resolved");
          } catch (e) {
            doneRep(`skipped: ${e instanceof Error ? e.message.slice(0, 80) : "error"}`);
            break;
          }
          debug.push({ pass, patches, issues: [...issues] });
        }

        if (!html.includes("<")) {
          send({ t: "error", error: "Generation produced no usable HTML." });
        } else {
          send({
            t: "result",
            html: injectBridge(html),
            provider,
            debug: {
              passes: debug.length,
              repaired: debug.length > 1,
              clean: issues.length === 0,
              steps: debug,
              remainingIssues: issues,
            },
          });
        }
      } catch (err) {
        send({ t: "error", error: err instanceof Error ? err.message : "Generation failed." });
      } finally {
        controller.close();
      }
    },
  });

  return new Response(stream, {
    headers: {
      "Content-Type": "application/x-ndjson",
      "Cache-Control": "no-cache, no-transform",
    },
  });
}
