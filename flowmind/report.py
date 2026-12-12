"""Interactive HTML Audit Report Generator with Mermaid.js DAGs, Trade-off Matrix & Entropy Diagnostics."""

from __future__ import annotations

import html
from pathlib import Path

from flowmind.graph import DiGraph
from flowmind.schemas import (
    AgentExecutionReport,
    ArchaeologyReport,
    CouncilVerdict,
    RetrospectiveReport,
    TaskDirectiveSpec,
)


def render_html_audit_report(
    report: ArchaeologyReport,
    verdict: CouncilVerdict,
    spec: TaskDirectiveSpec,
    exec_report: AgentExecutionReport,
    retro: RetrospectiveReport,
    graph: DiGraph,
) -> str:
    esc = html.escape
    mermaid_src = graph.to_mermaid(max_edges=45)

    module_rows = "\n".join(
        f"<tr>"
        f"<td><code>{esc(m.module_name)}</code></td>"
        f"<td>{esc(m.layer)}</td>"
        f"<td>{m.loc}</td>"
        f"<td>{m.fan_in}</td>"
        f"<td>{m.fan_out}</td>"
        f"<td>{m.instability:.2f}</td>"
        f"<td>{m.betweenness_centrality:.4f}</td>"
        f"<td>{m.pagerank:.4f}</td>"
        f"<td>{m.max_cyclomatic_complexity}</td>"
        f"</tr>"
        for m in sorted(report.modules, key=lambda x: (-x.betweenness_centrality, -x.fan_in, x.module_name))[:30]
    )

    matrix_rows = "\n".join(
        f"<tr>"
        f"<td><b>{esc(r.strategy_name)}</b></td>"
        f"<td>{r.blast_radius_safety}</td>"
        f"<td>{r.decoupling_gain}</td>"
        f"<td>{r.invariant_enforcement}</td>"
        f"<td>{r.delivery_velocity}</td>"
        f"<td><b>{r.weighted_score:.2f}</b></td>"
        f"</tr>"
        for r in verdict.round_3_matrix
    )

    gate_rows = "\n".join(
        f"<tr>"
        f"<td><code>{esc(g.gate_id)}</code></td>"
        f"<td>{esc(g.gate_name)}</td>"
        f"<td><span class='badge {g.status.lower()}'>{esc(g.status)}</span></td>"
        f"<td>{esc(g.details)}</td>"
        f"</tr>"
        for g in exec_report.gates
    )

    churn_rows = "\n".join(
        f"<tr>"
        f"<td><code>{esc(c.file_path)}</code></td>"
        f"<td>{c.commit_count}</td>"
        f"<td>{c.unique_authors}</td>"
        f"<td>{c.author_entropy:.3f}</td>"
        f"<td>{c.pielou_evenness:.3f}</td>"
        f"<td>{c.firefighting_bursts}</td>"
        f"<td>{c.firefighting_intensity:.3f}</td>"
        f"</tr>"
        for c in report.churn_hotspots[:15]
    ) or "<tr><td colspan='7'>No git commit history mined in target directory.</td></tr>"

    invariants_html = "\n".join(f"<li><code>{esc(i)}</code></li>" for i in retro.invariants)
    dead_ends_html = "\n".join(f"<li>{esc(d)}</li>" for d in retro.ruled_out)
    lessons_html = "\n".join(f"<li>{esc(t)}</li>" for t in retro.takeaways)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>FlowMind Audit: {esc(report.repo_name)}</title>
<script src="https://cdn.jsdelivr.net/npm/mermaid@10/dist/mermaid.min.js"></script>
<style>
:root {{ --bg:#F3F5F2; --surface:#fff; --ink:#16202E; --muted:#5B6675; --line:#D5DBD3; --accent:#2744E8; --ok:#17795E; --bad:#B8322A; --code:#E8ECE6; }}
@media(prefers-color-scheme:dark) {{ :root {{ --bg:#101620; --surface:#171F2B; --ink:#E6EBF2; --muted:#9AA6B6; --line:#2A3443; --accent:#8FA3FF; --ok:#4FC3A1; --bad:#FF8A80; --code:#0C121A; }} }}
body {{ margin:0; padding:2rem 1.25rem; background:var(--bg); color:var(--ink); font:400 1rem/1.6 system-ui,sans-serif; }}
.wrap {{ max-width:1080px; margin:0 auto; }}
.card {{ background:var(--surface); border:1px solid var(--line); border-radius:8px; padding:1.5rem; margin-bottom:1.5rem; }}
.stats {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:1rem; margin:1.25rem 0; }}
.stat {{ background:var(--code); padding:1rem; border-radius:6px; }}
.stat b {{ display:block; font-size:1.75rem; line-height:1.1; }}
table {{ width:100%; border-collapse:collapse; font-size:.88rem; }}
th, td {{ text-align:left; padding:.55rem .6rem; border-bottom:1px solid var(--line); }}
code, pre {{ font-family:ui-monospace,monospace; background:var(--code); padding:.15rem .35rem; border-radius:4px; }}
.badge {{ padding:.2rem .5rem; border-radius:4px; font-size:.75rem; font-weight:700; }}
.badge.passed {{ background:rgba(23,121,94,.15); color:var(--ok); }}
.badge.failed {{ background:rgba(184,50,42,.15); color:var(--bad); }}
.badge.skipped {{ background:rgba(128,128,128,.15); color:var(--muted); }}
</style>
</head>
<body>
<div class="wrap">
  <div class="card">
    <div style="font-size:.85rem;color:var(--accent);font-weight:700">FLOWMIND ARCHITECTURAL AUDIT REPORT · {esc(retro.stage)}</div>
    <h1 style="margin:.3rem 0">{esc(report.repo_name)}</h1>
    <p style="color:var(--muted);margin:0">Accredited Owner: <b>{esc(retro.credit_owner)}</b> · Task ID: <code>{esc(spec.task_id)}</code></p>
    <div class="stats">
      <div class="stat"><b>{report.modules_scanned}</b><span>Modules Scanned</span></div>
      <div class="stat"><b>{report.call_boundaries}</b><span>Call Boundaries</span></div>
      <div class="stat"><b>{len(report.dependency_cycles)}</b><span>Dependency Cycles</span></div>
      <div class="stat"><b>{report.repo_author_entropy:.2f}</b><span>Conway Entropy (H)</span></div>
      <div class="stat"><b>{len(report.intent_tags)}</b><span>Intent Tags</span></div>
    </div>
  </div>

  <div class="card">
    <h2>Component Flow &amp; Import DAG (Mermaid.js)</h2>
    <div class="mermaid">
{esc(mermaid_src)}
    </div>
  </div>

  <div class="card">
    <h2>Verification Gates</h2>
    <table>
      <thead><tr><th>Gate</th><th>Name</th><th>Status</th><th>Details</th></tr></thead>
      <tbody>{gate_rows}</tbody>
    </table>
  </div>

  <div class="card">
    <h2>Deliberation Council Trade-Off Matrix (3 Rounds)</h2>
    <p><b>Winning Strategy:</b> {esc(verdict.winning_strategy)} ({esc(verdict.consensus_type)})</p>
    <table>
      <thead><tr><th>Strategy</th><th>Blast Radius</th><th>Decoupling</th><th>Invariants</th><th>Velocity</th><th>Weighted Score</th></tr></thead>
      <tbody>{matrix_rows}</tbody>
    </table>
  </div>

  <div class="card">
    <h2>Module Topology (Brandes Betweenness, PageRank &amp; Instability)</h2>
    <table>
      <thead><tr><th>Module</th><th>Layer</th><th>LOC</th><th>Fan-In</th><th>Fan-Out</th><th>Instability</th><th>Betweenness</th><th>PageRank</th><th>Max CC</th></tr></thead>
      <tbody>{module_rows}</tbody>
    </table>
  </div>

  <div class="card">
    <h2>Conway Author Entropy &amp; Firefighting Hotspots</h2>
    <table>
      <thead><tr><th>File</th><th>Commits</th><th>Authors</th><th>Entropy H</th><th>Evenness J</th><th>&lt;=72h Bursts</th><th>Decay Intensity</th></tr></thead>
      <tbody>{churn_rows}</tbody>
    </table>
  </div>

  <div class="card">
    <h2>What We Learned (Retrospective)</h2>
    <p><b>Executive Summary:</b> {esc(retro.summary)}</p>
    <p><b>Developer Mental Model:</b> {esc(retro.intent)}</p>
    <h3>Non-Negotiable Invariants</h3><ul>{invariants_html}</ul>
    <h3>Ruled-Out Dead Ends</h3><ul>{dead_ends_html}</ul>
    <h3>Engineering Lessons</h3><ol>{lessons_html}</ol>
  </div>
</div>
<script>if (window.mermaid) mermaid.initialize({{ startOnLoad: true, theme: "neutral" }});</script>
</body>
</html>
"""


def write_html_audit_report(output_path: str | Path, **kwargs) -> Path:
    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_html_audit_report(**kwargs), encoding="utf-8")
    return out
