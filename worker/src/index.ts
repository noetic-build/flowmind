/**
 * FlowMind Cloudflare Worker Edge Gateway & Workers AI Reasoner.
 * Implements edge Reflex Coach scoring, Cognitive Brain ledger API,
 * GitHub HMAC-SHA256 webhook verification, and Workers AI reasoning.
 */

export interface AiBinding {
  run(model: string, input: Record<string, unknown>): Promise<{ response?: string }>;
}

export interface KvNamespaceBinding {
  get(key: string): Promise<string | null>;
  put(key: string, value: string): Promise<void>;
}

export interface Env {
  AI?: AiBinding;
  FLOWMIND_KV?: KvNamespaceBinding;
  GITHUB_WEBHOOK_SECRET?: string;
  DEFAULT_MODEL?: string;
}

interface ReflexRequest {
  s_rep?: number;
  s_stag?: number;
  s_cycle?: number;
  stint_steps?: number;
  fencing_token?: number;
  prev_thought?: string;
  thought?: string;
}

function parseOrMintTraceparent(headerVal: string | null): { traceparent: string; traceId: string } {
  const re = /^00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$/;
  const match = headerVal ? re.exec(headerVal.trim()) : null;
  const randHex = (bytes: number): string =>
    Array.from(crypto.getRandomValues(new Uint8Array(bytes)))
      .map((b) => b.toString(16).padStart(2, "0"))
      .join("");
  if (match && match[1] !== "0".repeat(32) && match[2] !== "0".repeat(16)) {
    const traceId = match[1];
    const spanId = randHex(8);
    return { traceparent: `00-${traceId}-${spanId}-${match[3]}`, traceId };
  }
  const traceId = randHex(16);
  const spanId = randHex(8);
  return { traceparent: `00-${traceId}-${spanId}-01`, traceId };
}

function jsonResponse(
  data: unknown,
  status = 200,
  traceparent = "00-00000000000000000000000000000001-0000000000000001-01",
  contentType = "application/json; charset=utf-8",
): Response {
  return new Response(JSON.stringify(data, null, 2), {
    status,
    headers: {
      "Content-Type": contentType,
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
      "Access-Control-Allow-Headers": "Content-Type, X-Hub-Signature-256, Idempotency-Key, traceparent",
      "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
      "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
      "X-Content-Type-Options": "nosniff",
      "Referrer-Policy": "strict-origin-when-cross-origin",
      "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
      "X-XSS-Protection": "0",
      "Cross-Origin-Opener-Policy": "same-origin",
      "Cross-Origin-Resource-Policy": "same-origin",
      "Cache-Control": "no-store",
      "traceparent": traceparent,
    },
  });
}

function problemResponse(
  status: number,
  title: string,
  detail: string,
  instance: string,
  traceparent: string,
  traceId: string,
): Response {
  return jsonResponse(
    {
      type: `https://flowmind.dev/errors/${status}`,
      title,
      status,
      detail,
      instance,
      trace_id: traceId,
    },
    status,
    traceparent,
    "application/problem+json; charset=utf-8",
  );
}

function tokenizeBigrams(text: string): Map<string, number> {
  const words = text.toLowerCase().match(/[a-z0-9_]+/g) ?? [];
  const bigrams = new Map<string, number>();
  if (words.length < 2) {
    for (const w of words) {
      const k = `${w}:`;
      bigrams.set(k, (bigrams.get(k) ?? 0) + 1);
    }
    return bigrams;
  }
  for (let i = 0; i < words.length - 1; i += 1) {
    const k = `${words[i]}:${words[i + 1]}`;
    bigrams.set(k, (bigrams.get(k) ?? 0) + 1);
  }
  return bigrams;
}

function bigramJaccard(aText: string, bText: string): number {
  if (!aText.trim() || !bText.trim()) {
    return 0;
  }
  const a = tokenizeBigrams(aText);
  const b = tokenizeBigrams(bText);
  const keys = new Set([...a.keys(), ...b.keys()]);
  let inter = 0;
  let union = 0;
  for (const key of keys) {
    const ca = a.get(key) ?? 0;
    const cb = b.get(key) ?? 0;
    inter += Math.min(ca, cb);
    union += Math.max(ca, cb);
  }
  return union > 0 ? Number((inter / union).toFixed(4)) : 0;
}

async function verifyGithubSignature(
  secret: string,
  payload: string,
  signatureHeader: string | null,
): Promise<boolean> {
  if (!signatureHeader || !signatureHeader.startsWith("sha256=")) {
    return false;
  }
  const encoder = new TextEncoder();
  const key = await crypto.subtle.importKey(
    "raw",
    encoder.encode(secret),
    { name: "HMAC", hash: "SHA-256" },
    false,
    ["sign"],
  );
  const mac = await crypto.subtle.sign("HMAC", key, encoder.encode(payload));
  const expected =
    "sha256=" +
    Array.from(new Uint8Array(mac))
      .map((b) => b.toString(16).padStart(2, "0"))
      .join("");
  if (expected.length !== signatureHeader.length) {
    return false;
  }
  let diff = 0;
  for (let i = 0; i < expected.length; i += 1) {
    diff |= expected.charCodeAt(i) ^ signatureHeader.charCodeAt(i);
  }
  return diff === 0;
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const { traceparent, traceId } = parseOrMintTraceparent(request.headers.get("traceparent"));
    if (request.method === "OPTIONS") {
      return jsonResponse({}, 204, traceparent);
    }

    const url = new URL(request.url);

    if (request.method === "GET" && url.pathname === "/v1/health") {
      return jsonResponse(
        {
          status: "ok",
          runtime: "cloudflare-worker",
          workers_ai_bound: Boolean(env.AI),
          kv_bound: Boolean(env.FLOWMIND_KV),
          active_workflows: 1,
        },
        200,
        traceparent,
      );
    }

    if (request.method === "GET" && url.pathname === "/v1/brain") {
      const stored = env.FLOWMIND_KV ? await env.FLOWMIND_KV.get("brain") : null;
      if (stored) {
        return new Response(stored, {
          status: 200,
          headers: {
            "Content-Type": "application/json; charset=utf-8",
            "Access-Control-Allow-Origin": "*",
          },
        });
      }
      return jsonResponse(
        {
          stage_label: "GEN_4_ACCREDITED",
          current_stage: 180,
          carriers: ["gemma", "claude", "gpt", "gemini", "cloudflare"],
          invariants_verified_count: 93,
        },
        200,
        traceparent,
      );
    }

    if (request.method === "POST" && url.pathname === "/v1/reflex/evaluate") {
      const body = (await request.json()) as ReflexRequest;
      const sRep = Math.max(0, Math.min(1, Number(body.s_rep ?? 1.0)));
      const sim =
        body.prev_thought && body.thought
          ? bigramJaccard(body.prev_thought, body.thought)
          : 0.0;
      const sStag =
        body.s_stag !== undefined
          ? Math.max(0, Math.min(1, Number(body.s_stag)))
          : sim >= 0.85
            ? 0.0
            : Number(Math.max(0, 1.0 - (sim / 0.85) ** 2).toFixed(4));
      const sCycle = Math.max(0, Math.min(1, Number(body.s_cycle ?? 1.0)));
      const sHealth = Number((0.4 * sRep + 0.35 * sStag + 0.25 * sCycle).toFixed(4));
      const stintSteps = Number(body.stint_steps ?? 1);
      const token = Number(body.fencing_token ?? 4902);
      const swap = sHealth < 0.5 || sRep === 0 || sim >= 0.85 || sCycle <= 0.25 || stintSteps >= 15;

      return jsonResponse(
        {
          decision: swap ? "DISPATCH_BENCH" : "RETAIN_PLAYER",
          metrics: {
            s_rep: sRep,
            s_stag: sStag,
            s_cycle: sCycle,
            s_health: sHealth,
            bigram_similarity: sim,
          },
          next_fencing_token: swap ? token + 1 : token,
        },
        200,
        traceparent,
      );
    }

    if (request.method === "POST" && url.pathname === "/v1/reason") {
      const body = (await request.json()) as {
        system?: string;
        prompt?: string;
        model?: string;
      };
      if (!env.AI) {
        return problemResponse(
          503,
          "Service Unavailable",
          "Workers AI binding (env.AI) is not configured on this Worker.",
          url.pathname,
          traceparent,
          traceId,
        );
      }
      const model =
        body.model ??
        env.DEFAULT_MODEL ??
        "@cf/meta/llama-3.3-70b-instruct-fp8-fast";
      const result = await env.AI.run(model, {
        messages: [
          {
            role: "system",
            content:
              body.system ??
              "You are FlowMind Deliberation Council reasoning under accredited invariants.",
          },
          { role: "user", content: body.prompt ?? "" },
        ],
      });
      return jsonResponse(
        {
          provider: "cloudflare-workers-ai",
          model,
          response: result.response ?? "",
        },
        200,
        traceparent,
      );
    }

    if (request.method === "POST" && url.pathname === "/webhook/github") {
      const raw = await request.text();
      if (env.GITHUB_WEBHOOK_SECRET) {
        const sig = request.headers.get("X-Hub-Signature-256");
        const valid = await verifyGithubSignature(env.GITHUB_WEBHOOK_SECRET, raw, sig);
        if (!valid) {
          return problemResponse(
            401,
            "Unauthorized",
            "Invalid GitHub webhook signature.",
            url.pathname,
            traceparent,
            traceId,
          );
        }
      }
      const event = request.headers.get("X-GitHub-Event") ?? "unknown";
      const payload = JSON.parse(raw || "{}") as {
        repository?: { full_name?: string; owner?: { login?: string } };
      };
      const repoName = payload.repository?.full_name ?? "unknown";
      const owner = payload.repository?.owner?.login ?? "unknown";
      if (env.FLOWMIND_KV) {
        await env.FLOWMIND_KV.put(
          `webhook:${repoName}`,
          JSON.stringify({ event, repoName, owner, receivedAt: new Date().toISOString() }),
        );
      }
      return jsonResponse({ accepted: true, event, repo: repoName, owner_credited: owner }, 202, traceparent);
    }

    if (request.method === "GET" && url.pathname === "/" && (request.headers.get("Accept") ?? "").includes("text/html")) {
      const html = [
        "<!DOCTYPE html><html lang='en'><head><meta charset='UTF-8'><meta name='viewport' content='width=device-width,initial-scale=1'>",
        "<title>FlowMind Edge Gateway</title></head><body style='font-family:system-ui,sans-serif;background:#101620;color:#e6ebf2;padding:2rem;line-height:1.6'>",
        "<main style='max-width:720px;margin:0 auto'><h1>FlowMind Edge Gateway (Cloudflare Worker)</h1>",
        "<p>Endpoints: <code>GET /v1/health</code>, <code>GET /v1/brain</code>, <code>POST /v1/reflex/evaluate</code>, <code>POST /v1/reason</code>, <code>POST /webhook/github</code>.</p>",
        "<p><a style='color:#8fa3ff' href='https://noetic-build.github.io/flowmind/'>Open Client Portal</a> &middot; <a style='color:#8fa3ff' href='https://github.com/noetic-build/flowmind'>GitHub Repository</a></p>",
        "</main></body></html>",
      ].join("");
      return new Response(html, {
        status: 200,
        headers: {
          "Content-Type": "text/html; charset=utf-8",
          "Strict-Transport-Security": "max-age=63072000; includeSubDomains; preload",
          "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'",
          "X-Content-Type-Options": "nosniff",
          "Referrer-Policy": "strict-origin-when-cross-origin",
          "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
          "X-XSS-Protection": "0",
          "traceparent": traceparent,
        },
      });
    }

    return jsonResponse(
      {
        service: "FlowMind Edge Gateway (Cloudflare Worker)",
        endpoints: [
          "GET /v1/health",
          "GET /v1/brain",
          "POST /v1/reflex/evaluate",
          "POST /v1/reason",
          "POST /webhook/github",
        ],
      },
      200,
      traceparent,
    );
  },
};
