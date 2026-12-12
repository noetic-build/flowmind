"""FlowMind CLI entrypoint supporting full audits, dev tools, HTML reports, learning, and `serve`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from flowmind import __version__
from flowmind.brain import CognitiveBrain
from flowmind.engine import run_flowmind_pipeline
from flowmind.prr import run_prr_audit
from flowmind.sbom import write_cyclonedx_sbom
from flowmind.server import serve_cockpit
from flowmind.tools import debug_error, explain_module, guide_change


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="flowmind",
        description="FlowMind: Autonomous Multi-Agent Cognitive Engine & Invariant-Guarded Refactoring",
    )
    parser.add_argument("target", nargs="?", default=".", help="Repository path or 'serve' subcommand")
    parser.add_argument("--version", action="version", version=f"flowmind {__version__}")
    parser.add_argument("--repo-owner", default=None, help="Explicit repository owner/author to credit")
    parser.add_argument(
        "--tier",
        default="auto",
        choices=["auto", "1", "2", "3"],
        help="Execution tier (default: auto)",
    )
    parser.add_argument(
        "--model-provider",
        default="auto",
        choices=["auto", "heuristic", "gemma", "claude", "gpt", "gemini", "cloudflare"],
        help="Model carrier provider",
    )
    parser.add_argument("--dry-run", action="store_true", help="Audit and verify gates without mutating files")
    parser.add_argument("--apply", action="store_true", help="Apply generated directives under CoW snapshot guard")
    parser.add_argument("--fail-on-gates", action="store_true", help="Exit non-zero if any verification gate fails")
    parser.add_argument("--no-tests", action="store_true", help="Skip unittest suite gate")
    parser.add_argument("--learn", action="store_true", default=True, help="Record stage & owner credit in Cognitive Brain")
    parser.add_argument("--no-learn", action="store_false", dest="learn", help="Do not persist stage to Cognitive Brain")
    parser.add_argument("--evolution-ledger", default=None, help="Path to MODEL_EVOLUTION.md to append credit entry")
    parser.add_argument("--report-html", default=None, help="Write interactive HTML audit report to path")
    parser.add_argument("--spec-out", default=None, help="Write compiled TaskDirectiveSpec JSON to path")
    parser.add_argument("--prr", action="store_true", help="Run 9-Layer Production Readiness Review (PRR) gate")
    parser.add_argument("--risk-tier", default="L2", choices=["L1", "L2", "L3"], help="ASVS/PRR calibration tier")
    parser.add_argument("--sbom", default=None, metavar="FILE", help="Emit CycloneDX 1.6 SBOM JSON to path")
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output")

    # Developer helper flags matching the Wall of Evolution CLI spec
    parser.add_argument("--explain", default=None, metavar="FILE", help="Explain a module's mental model & recipes")
    parser.add_argument("--debug", default=None, metavar="ERROR", help="Diagnose a stack trace or error message")
    parser.add_argument("--guide", default=None, metavar="CHANGE", help="Map a proposed change against layer invariants")
    parser.add_argument("--retro", default=None, metavar="REPO_OR_SESSION", help="Display or synthesize a retrospective")

    # Server options (for `flowmind serve`)
    parser.add_argument("--host", default="127.0.0.1", help="Host for `flowmind serve`")
    parser.add_argument("--port", type=int, default=8000, help="Port for `flowmind serve`")
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        return _run_cli(argv)
    except (FileNotFoundError, ValueError, OSError) as exc:
        print(f"flowmind error: {exc}", file=sys.stderr)
        return 2


def _handle_utility_modes(args: argparse.Namespace) -> int | None:
    if args.sbom:
        out = write_cyclonedx_sbom(args.target, args.sbom)
        print(f"CycloneDX 1.6 SBOM written to {out}")
        if not args.prr:
            return 0
    if args.prr:
        prr = run_prr_audit(args.target, risk_tier=args.risk_tier)
        print(prr.model_dump_json(indent=2))
        return 1 if (args.fail_on_gates and prr.overall_status == "FAIL") else 0
    if args.explain:
        print(json.dumps(explain_module(args.explain, repo_path=args.target), indent=2))
        return 0
    if args.debug:
        print(json.dumps(debug_error(args.debug, repo_path=args.target), indent=2))
        return 0
    if args.guide:
        print(json.dumps(guide_change(args.guide, repo_path=args.target), indent=2))
        return 0
    return None


def _run_cli(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    # Subcommand: `flowmind serve`
    if args.target == "serve":
        srv = serve_cockpit(host=args.host, port=args.port, workspace=".")
        print(f"FlowMind Engine listening on http://{args.host}:{args.port}/dashboard")
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            srv.shutdown()
        return 0

    util_exit = _handle_utility_modes(args)
    if util_exit is not None:
        return util_exit

    if args.retro:
        brain = CognitiveBrain(Path(args.target) / ".flowmind" / "brain.json")
        if args.retro in brain.state.retrospectives:
            print(brain.state.retrospectives[args.retro].model_dump_json(indent=2))
            return 0
        # Synthesize fresh retrospective for target repo
        res = run_flowmind_pipeline(
            args.target,
            repo_owner=args.repo_owner,
            model_provider=args.model_provider,
            dry_run=True,
            learn=False,
            run_tests=False,
        )
        print(res.retrospective.model_dump_json(indent=2))
        return 0

    # Full FlowMind Pipeline
    dry_run = True if args.dry_run or not args.apply else False
    result = run_flowmind_pipeline(
        args.target,
        repo_owner=args.repo_owner,
        model_provider=args.model_provider,
        dry_run=dry_run,
        learn=args.learn,
        report_html=args.report_html,
        evolution_ledger_path=args.evolution_ledger,
        run_tests=not args.no_tests,
    )

    if args.spec_out:
        out = Path(args.spec_out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(result.spec.model_dump_json(indent=2), encoding="utf-8")

    if args.json:
        payload = {
            "task_id": result.spec.task_id,
            "stage": result.stage.stage,
            "owner_credited": result.retrospective.credit_owner,
            "modules_scanned": result.archaeology.modules_scanned,
            "call_boundaries": result.archaeology.call_boundaries,
            "dependency_cycles": result.archaeology.dependency_cycles,
            "repo_author_entropy": result.archaeology.repo_author_entropy,
            "winning_strategy": result.verdict.winning_strategy,
            "all_gates_passed": result.execution.all_gates_passed,
            "gates": [g.model_dump() for g in result.execution.gates],
            "html_report": str(result.html_report_path) if result.html_report_path else None,
        }
        print(json.dumps(payload, indent=2))
    else:
        print(f"FlowMind Stage {result.stage.stage} | {result.archaeology.repo_name} | Owner: {result.retrospective.credit_owner}")
        print(f"  Modules: {result.archaeology.modules_scanned} | Call Boundaries: {result.archaeology.call_boundaries} | Cycles: {len(result.archaeology.dependency_cycles)} | Entropy H: {result.archaeology.repo_author_entropy:.2f}")
        print(f"  Verdict: {result.verdict.winning_strategy} ({result.verdict.consensus_type})")
        for g in result.execution.gates:
            print(f"  [{g.status}] {g.gate_id} {g.gate_name}: {g.details}")
        if result.html_report_path:
            print(f"  HTML Audit Report: {result.html_report_path}")

    if args.fail_on_gates and not result.execution.all_gates_passed:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
