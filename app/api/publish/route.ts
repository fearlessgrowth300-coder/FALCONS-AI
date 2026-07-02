import { NextRequest, NextResponse } from "next/server";

export const runtime = "nodejs";
export const maxDuration = 120;

const VERCEL_TOKEN = process.env.VERCEL_TOKEN;
const VERCEL_TEAM_ID = process.env.VERCEL_TEAM_ID; // optional
const GITHUB_TOKEN = process.env.GITHUB_TOKEN;
const GITHUB_OWNER = process.env.GITHUB_OWNER;
const GITHUB_REPO = process.env.GITHUB_REPO;

function slugify(name: string): string {
  return (
    (name || "falconforge-site")
      .toLowerCase()
      .replace(/[^a-z0-9-]+/g, "-")
      .replace(/^-+|-+$/g, "")
      .slice(0, 90) || "falconforge-site"
  );
}

// --- Vercel: deploy a single index.html as a production static site ---------
async function deployToVercel(html: string, name: string) {
  const teamQ = VERCEL_TEAM_ID ? `?teamId=${VERCEL_TEAM_ID}` : "";
  const res = await fetch(`https://api.vercel.com/v13/deployments${teamQ}`, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${VERCEL_TOKEN}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      name,
      files: [{ file: "index.html", data: html }],
      projectSettings: { framework: null },
      target: "production",
    }),
  });
  const data = await res.json();
  if (!res.ok) {
    throw new Error(`Vercel: ${data?.error?.message || res.status}`);
  }

  const id: string = data.id;
  let url: string = data.url; // e.g. falconforge-site-abc.vercel.app
  // Poll until the deployment is READY (static deploys finish in a few seconds).
  for (let i = 0; i < 30; i++) {
    const s = await fetch(`https://api.vercel.com/v13/deployments/${id}${teamQ}`, {
      headers: { Authorization: `Bearer ${VERCEL_TOKEN}` },
    });
    const sd = await s.json();
    if (sd.readyState === "READY") {
      url = sd.url || url;
      break;
    }
    if (sd.readyState === "ERROR") throw new Error("Vercel deployment failed to build.");
    await new Promise((r) => setTimeout(r, 1500));
  }
  return `https://${url}`;
}

// --- GitHub: commit index.html into a configured repo ----------------------
async function pushToGitHub(html: string) {
  const base = `https://api.github.com/repos/${GITHUB_OWNER}/${GITHUB_REPO}/contents/index.html`;
  const headers = {
    Authorization: `Bearer ${GITHUB_TOKEN}`,
    Accept: "application/vnd.github+json",
    "Content-Type": "application/json",
  };
  // If the file already exists we need its sha to update it.
  let sha: string | undefined;
  const existing = await fetch(base, { headers });
  if (existing.ok) sha = (await existing.json()).sha;

  const res = await fetch(base, {
    method: "PUT",
    headers,
    body: JSON.stringify({
      message: "Publish from FalconForge",
      content: Buffer.from(html, "utf-8").toString("base64"),
      ...(sha ? { sha } : {}),
    }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(`GitHub: ${data?.message || res.status}`);
  return data?.content?.html_url as string;
}

export async function POST(req: NextRequest) {
  let html: string;
  let name = "falconforge-site";
  try {
    const body = await req.json();
    html = body.html;
    if (body.name) name = body.name;
  } catch {
    return NextResponse.json({ error: "Invalid request body." }, { status: 400 });
  }
  if (!html || typeof html !== "string") {
    return NextResponse.json({ error: "No HTML to publish." }, { status: 400 });
  }

  if (!VERCEL_TOKEN && !GITHUB_TOKEN) {
    return NextResponse.json(
      {
        error:
          "No publish target configured. Add VERCEL_TOKEN (free at vercel.com/account/tokens) to .env.local and restart. Optionally add GITHUB_TOKEN + GITHUB_OWNER + GITHUB_REPO.",
      },
      { status: 400 },
    );
  }

  const result: { vercelUrl?: string; githubUrl?: string; errors: string[] } = { errors: [] };
  const slug = slugify(name);

  if (VERCEL_TOKEN) {
    try {
      result.vercelUrl = await deployToVercel(html, slug);
    } catch (e) {
      result.errors.push(e instanceof Error ? e.message : "Vercel deploy failed.");
    }
  }
  if (GITHUB_TOKEN && GITHUB_OWNER && GITHUB_REPO) {
    try {
      result.githubUrl = await pushToGitHub(html);
    } catch (e) {
      result.errors.push(e instanceof Error ? e.message : "GitHub push failed.");
    }
  }

  if (!result.vercelUrl && !result.githubUrl) {
    return NextResponse.json(
      { error: result.errors.join(" | ") || "Publish failed." },
      { status: 502 },
    );
  }
  return NextResponse.json(result);
}
