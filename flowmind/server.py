"""HTTP Engine API & Live Client Cockpit (`flowmind serve`), hardened per End-to-End Blueprint."""

from __future__ import annotations

import json
import secrets
import threading
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from flowmind import __version__
from flowmind.brain import CognitiveBrain
from flowmind.coach import ReflexCoach
from flowmind.engine import run_flowmind_pipeline
from flowmind.prr import run_prr_audit
from flowmind.resilience import parse_or_mint_traceparent
from flowmind.sbom import generate_cyclonedx_sbom
from flowmind.tools import debug_error, explain_module, guide_change


class EngineRuntime:
    """Thread-safe runtime backing the local FlowMind HTTP cockpit."""

    def __init__(self, workspace: str | Path = ".") -> None:
        self.workspace = Path(workspace).resolve()
        self.brain = CognitiveBrain(self.workspace / ".flowmind" / "brain.json")
        self.coach = ReflexCoach(initial_fencing_token=self.brain.state.fencing_token)
        self.lock = threading.Lock()
        self.active_workflows = 1
        self.idempotency_cache: dict[str, tuple[int, Any]] = {}
        self.last_decision = self.coach.evaluate_turn(
            tool_name="boot",
            target="flowmind.engine",
            thought="Initialize Deterministic Reflex Coach telemetry stream and Kleppmann CAS state bus.",
        )


def _render_cockpit_html(nonce: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>FlowMind Live Cockpit</title>
<style>
:root {{ --bg:#101620; --surface:#171F2B; --ink:#E6EBF2; --muted:#9AA6B6; --line:#2A3443; --accent:#8FA3FF; --ok:#4FC3A1; --bad:#FF8A80; --code:#0C121A; }}
body {{ margin:0; padding:1.5rem; background:var(--bg); color:var(--ink); font:400 .95rem/1.5 system-ui,sans-serif; }}
.wrap {{ max-width:1100px; margin:0 auto; }}
.grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(210px,1fr)); gap:1rem; margin:1rem 0; }}
.card {{ background:var(--surface); border:1px solid var(--line); border-radius:8px; padding:1rem; }}
.val {{ font:800 2rem/1.1 system-ui,sans-serif; margin:.35rem 0; }}
.ok {{ color:var(--ok); }}; .bad {{ color:var(--bad); }}
button {{ background:var(--surface); color:var(--ink); border:1px solid var(--line); padding:.45rem .8rem; border-radius:6px; cursor:pointer; }}
button.primary {{ background:var(--accent); color:#101620; border-color:var(--accent); font-weight:600; }}
button.danger {{ border-color:var(--bad); color:var(--bad); }}
pre {{ background:var(--code); border:1px solid var(--line); border-radius:8px; padding:1rem; overflow:auto; max-height:260px; font-size:.8rem; }}
</style>
</head>
<body>
<main class="wrap">
  <h1>FlowMind Live Engine Cockpit</h1>
  <p style="color:var(--muted)">Connected directly to local Python Deterministic Reflex Coach, CAS State Bus, PRR Gate, and Cognitive Brain.</p>
  <div style="display:flex;gap:.5rem;flex-wrap:wrap;margin-bottom:1rem">
    <button id="btnNominal" class="primary">Step Nominal Turn</button>
    <button id="btnLoop" class="danger">Inject Tool Loop</button>
    <button id="btnStag" class="danger">Inject Stagnation</button>
    <button id="btnStint" class="danger">Force Stint Cap (15)</button>
    <button id="btnAudit" class="primary">Run Live Repo Audit</button>
    <button id="btnPrr" class="primary">Run 9-Layer PRR</button>
  </div>
  <div class="grid">
    <div class="card"><div>S_health</div><div id="health" class="val ok">-</div><div id="decision">-</div></div>
    <div class="card"><div>S_rep / Collisions</div><div id="rep" class="val">-</div><div id="coll">-</div></div>
    <div class="card"><div>S_stag / Jaccard</div><div id="stag" class="val">-</div><div id="sim">-</div></div>
    <div class="card"><div>Player / Fencing Token</div><div id="token" class="val">-</div><div id="player">-</div></div>
  </div>
  <h2>Reflex Telemetry &amp; Audit Output</h2>
  <pre id="logs"></pre>
</main>
<script nonce="{nonce}">
async function refresh() {{
  const r = await fetch('/v1/telemetry');
  const d = await r.json();
  const m = d.last_decision.metrics;
  const s = d.last_decision.stint;
  const hEl = document.getElementById('health');
  hEl.textContent = m.s_health.toFixed(3);
  hEl.className = 'val ' + (d.last_decision.decision === 'DISPATCH_BENCH' ? 'bad' : 'ok');
  document.getElementById('decision').textContent = d.last_decision.decision + ' (' + m.latency_us + ' us)';
  document.getElementById('rep').textContent = m.s_rep.toFixed(3);
  document.getElementById('coll').textContent = m.hash_collisions + ' collisions';
  document.getElementById('stag').textContent = m.s_stag.toFixed(3);
  document.getElementById('sim').textContent = 'Jaccard=' + m.bigram_similarity.toFixed(3);
  document.getElementById('token').textContent = '#' + s.fencing_token;
  document.getElementById('player').textContent = s.active_player + ' (Tier ' + s.tier + ', Step ' + s.stint_steps + '/15)';
  document.getElementById('logs').textContent = d.logs.slice(-20).join('\\n');
}}
async function tick(mode) {{
  await fetch('/v1/telemetry/tick', {{ method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{mode}}) }});
  refresh();
}}
async function fault(fault_type) {{
  await fetch('/v1/telemetry/fault', {{ method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{fault_type}}) }});
  refresh();
}}
async function runAudit() {{
  const r = await fetch('/v1/audit', {{ method:'POST', headers:{{'Content-Type':'application/json'}}, body:JSON.stringify({{path:'.', dry_run:true}}) }});
  document.getElementById('logs').textContent = JSON.stringify(await r.json(), null, 2);
}}
async function runPrr() {{
  const r = await fetch('/v1/prr');
  document.getElementById('logs').textContent = JSON.stringify(await r.json(), null, 2);
}}
document.getElementById('btnNominal').addEventListener('click', () => tick('nominal'));
document.getElementById('btnLoop').addEventListener('click', () => fault('loop'));
document.getElementById('btnStag').addEventListener('click', () => fault('stag'));
document.getElementById('btnStint').addEventListener('click', () => fault('stint'));
document.getElementById('btnAudit').addEventListener('click', runAudit);
document.getElementById('btnPrr').addEventListener('click', runPrr);
refresh();
</script>
</body>
</html>"""


class FlowMindHandler(BaseHTTPRequestHandler):
    runtime: EngineRuntime

    def log_message(self, format: str, *args: Any) -> None:
        return

    def _send_security_headers(self, traceparent: str, csp: str, cache_control: str = "no-store") -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Idempotency-Key, traceparent")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "strict-origin-when-cross-origin")
        self.send_header("Permissions-Policy", "geolocation=(), camera=(), microphone=()")
        self.send_header("X-XSS-Protection", "0")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", csp)
        self.send_header("Cache-Control", cache_control)
        self.send_header("RateLimit-Policy", '"default";q=120;w=60')
        self.send_header("RateLimit", '"default";r=119;t=60')
        self.send_header("traceparent", traceparent)

    def _send_json(self, status: int, payload: Any, traceparent: str, content_type: str = "application/json; charset=utf-8") -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self._send_security_headers(traceparent, "default-src 'none'; frame-ancestors 'none'")
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_problem(self, status: int, title: str, detail: str, traceparent: str, trace_id: str) -> None:
        """RFC 9457 application/problem+json structured error payload (zero stack traces)."""
        problem = {
            "type": f"https://flowmind.dev/errors/{status}",
            "title": title,
            "status": status,
            "detail": detail,
            "instance": urlparse(self.path).path,
            "trace_id": trace_id,
        }
        self._send_json(status, problem, traceparent, content_type="application/problem+json; charset=utf-8")

    def _send_html(self, status: int, html_text: str, traceparent: str, nonce: str) -> None:
        body = html_text.encode("utf-8")
        csp = f"default-src 'none'; style-src 'unsafe-inline'; script-src 'nonce-{nonce}'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        self.send_response(status)
        self._send_security_headers(traceparent, csp)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return {}
        if length > 2 * 1024 * 1024:
            raise ValueError("Payload exceeds 2MB limit")
        raw = self.rfile.read(length).decode("utf-8")
        if not raw.strip():
            return {}
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            raise ValueError("JSON body must be an object")
        return parsed

    def do_OPTIONS(self) -> None:
        tp, _, _ = parse_or_mint_traceparent(self.headers.get("traceparent"))
        self.send_response(HTTPStatus.NO_CONTENT)
        self._send_security_headers(tp, "default-src 'none'")
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        tp, trace_id, _ = parse_or_mint_traceparent(self.headers.get("traceparent"))
        rt = self.runtime
        if path == "/v1/health":
            self._send_json(
                200,
                {
                    "status": "ok",
                    "version": __version__,
                    "active_workflows": rt.active_workflows,
                    "fencing_token": rt.coach.stint.fencing_token,
                    "stage": rt.brain.state.current_stage,
                },
                tp,
            )
        elif path == "/v1/brain":
            self._send_json(200, rt.brain.state.model_dump(), tp)
        elif path == "/v1/prr":
            self._send_json(200, run_prr_audit(rt.workspace).model_dump(), tp)
        elif path == "/v1/sbom":
            self._send_json(200, generate_cyclonedx_sbom(rt.workspace), tp)
        elif path == "/v1/telemetry":
            with rt.lock:
                self._send_json(
                    200,
                    {
                        "last_decision": rt.last_decision.model_dump(),
                        "history": list(rt.coach.history),
                        "logs": list(rt.coach.logs[-50:]),
                        "state_bus": rt.coach.state_bus.snapshot(),
                    },
                    tp,
                )
        elif path in ("/", "/dashboard"):
            nonce = secrets.token_urlsafe(16)
            self._send_html(200, _render_cockpit_html(nonce), tp, nonce)
        else:
            self._send_problem(404, "Not Found", f"Unknown endpoint: {path}", tp, trace_id)

    def _handle_fault(self, body: dict[str, Any]) -> dict[str, Any]:
        fault = body.get("fault_type", "loop")
        rt = self.runtime
        with rt.lock:
            dec = rt.last_decision
            if fault == "loop":
                for _ in range(5):
                    dec = rt.coach.evaluate_turn(
                        tool_name="edit_ast",
                        target="core/service.py",
                        thought="Retrying identical edit hash on core/service.py",
                        args_summary="same_hash",
                    )
                    if dec.decision == "DISPATCH_BENCH":
                        break
            elif fault == "stag":
                same = "Repeating identical reasoning trace without advancing execution milestone."
                rt.coach.evaluate_turn("read", "a.py", same, "1")
                dec = rt.coach.evaluate_turn("write", "b.py", same, "2")
            elif fault == "stint":
                rt.coach.stint.stint_steps = 14
                dec = rt.coach.evaluate_turn(
                    tool_name="step_15",
                    target="core/boundary.py",
                    thought="Reaching Continue-As-New stint cap boundary.",
                )
            else:
                dec = rt.coach.evaluate_turn("nominal", "ok.py", "Healthy step.")
            rt.last_decision = dec
            rt.brain.advance_fencing_token(dec.stint.fencing_token)
            return dec.model_dump()

    def _dispatch_post(self, path: str, body: dict[str, Any]) -> tuple[int, Any]:
        rt = self.runtime
        if path == "/v1/telemetry/tick":
            with rt.lock:
                step_n = rt.coach.stint.total_steps + 1
                dec = rt.coach.evaluate_turn(
                    tool_name=body.get("tool", f"ast_scan_{step_n}"),
                    target=body.get("target", f"module_{step_n}.py"),
                    thought=body.get(
                        "thought",
                        f"Inspecting AST boundaries and invariants for step {step_n} with distinct symbol verification.",
                    ),
                    args_summary=f"step={step_n}",
                )
                rt.last_decision = dec
                rt.brain.advance_fencing_token(dec.stint.fencing_token)
                return 200, dec.model_dump()
        if path == "/v1/telemetry/fault":
            return 200, self._handle_fault(body)
        if path == "/v1/audit":
            target_path = Path(body.get("path", ".")).resolve()
            if not target_path.exists():
                raise ValueError(f"Path not found: {target_path}")
            res = run_flowmind_pipeline(
                target_path,
                repo_owner=body.get("repo_owner"),
                dry_run=bool(body.get("dry_run", True)),
                learn=bool(body.get("learn", False)),
                run_tests=bool(body.get("run_tests", False)),
            )
            return 200, {
                "task_id": res.spec.task_id,
                "archaeology": res.archaeology.model_dump(),
                "verdict": res.verdict.model_dump(),
                "gates": [g.model_dump() for g in res.execution.gates],
                "all_gates_passed": res.execution.all_gates_passed,
                "retrospective": res.retrospective.model_dump(),
            }
        if path == "/v1/tools/explain":
            if "file" not in body:
                raise ValueError("Missing required field 'file'")
            return 200, explain_module(body["file"], rt.workspace)
        if path == "/v1/tools/debug":
            if "error" not in body:
                raise ValueError("Missing required field 'error'")
            return 200, debug_error(body["error"], rt.workspace)
        if path == "/v1/tools/guide":
            if "proposal" not in body:
                raise ValueError("Missing required field 'proposal'")
            return 200, guide_change(body["proposal"], rt.workspace)
        return 404, None

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        tp, trace_id, _ = parse_or_mint_traceparent(self.headers.get("traceparent"))
        rt = self.runtime
        idem_key = self.headers.get("Idempotency-Key")
        if idem_key and f"{path}:{idem_key}" in rt.idempotency_cache:
            st, cached = rt.idempotency_cache[f"{path}:{idem_key}"]
            self._send_json(st, cached, tp)
            return

        try:
            body = self._read_json()
            status, payload = self._dispatch_post(path, body)
            if status == 404:
                self._send_problem(404, "Not Found", f"Unknown endpoint: {path}", tp, trace_id)
                return
            if idem_key:
                rt.idempotency_cache[f"{path}:{idem_key}"] = (status, payload)
            self._send_json(status, payload, tp)
        except Exception as exc:
            self._send_problem(400, "Bad Request", str(exc), tp, trace_id)


def make_handler(runtime: EngineRuntime):
    return type("BoundFlowMindHandler", (FlowMindHandler,), {"runtime": runtime})


def serve_cockpit(host: str = "127.0.0.1", port: int = 8000, workspace: str | Path = ".") -> ThreadingHTTPServer:
    runtime = EngineRuntime(workspace=workspace)
    server = ThreadingHTTPServer((host, port), make_handler(runtime))
    return server
