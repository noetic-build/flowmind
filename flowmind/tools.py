"""Developer onboarding & learning tools: --explain, --debug, --guide, --retro, and owner discovery."""

from __future__ import annotations

import ast
import re
import subprocess
from pathlib import Path
from typing import Any

from flowmind.archaeology import analyze_repository, compute_mccabe_complexity
from flowmind.checks import run_python_production_checks
from flowmind.schemas import (
    ArchaeologyReport,
    CouncilVerdict,
    RetrospectiveReport,
)


def discover_repo_owner(repo_path: str | Path, explicit_owner: str | None = None) -> str:
    """Discover repository owner from explicit flag, git remote URL, or top commit author."""
    if explicit_owner and explicit_owner.strip() and explicit_owner.strip() != "Unknown":
        return explicit_owner.strip()

    root = Path(repo_path).resolve()
    try:
        remote = subprocess.run(
            ["git", "-C", str(root), "remote", "get-url", "origin"],
            capture_output=True,
            text=True,
        )
        if remote.returncode == 0:
            url = remote.stdout.strip()
            m = re.search(r"github\.com[:/]([^/]+)/([^/.]+)", url)
            if m:
                return f"@{m.group(1)}"

        author = subprocess.run(
            ["git", "-C", str(root), "log", "-n1", "--format=%an"],
            capture_output=True,
            text=True,
        )
        if author.returncode == 0 and author.stdout.strip():
            return author.stdout.strip()
    except FileNotFoundError:
        pass

    return "Local Maintainer"


def _extract_module_symbols(tree: ast.Module) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    classes: list[dict[str, Any]] = []
    functions: list[dict[str, Any]] = []
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            doc = ast.get_docstring(node) or ""
            methods = [
                n.name
                for n in node.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("_")
            ]
            classes.append({"name": node.name, "doc": doc.splitlines()[0] if doc else "", "public_methods": methods})
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = ast.get_docstring(node) or ""
            args = [a.arg for a in node.args.args]
            functions.append(
                {
                    "name": node.name,
                    "signature": f"{node.name}({', '.join(args)})",
                    "complexity": compute_mccabe_complexity(node),
                    "doc": doc.splitlines()[0] if doc else "",
                }
            )
    return classes, functions


def explain_module(file_path: str | Path, repo_path: str | Path = ".") -> dict[str, Any]:
    """Turn a Python module into mental models, responsibilities, metrics, and usage recipes."""
    target = Path(file_path).resolve()
    root = Path(repo_path).resolve()
    if not target.exists():
        raise FileNotFoundError(f"Module not found: {file_path}")

    src = target.read_text(encoding="utf-8")
    tree = ast.parse(src, filename=str(target))
    mod_doc = ast.get_docstring(tree) or "No module docstring present."
    classes, functions = _extract_module_symbols(tree)

    report, _ = analyze_repository(root)
    rel = str(target.relative_to(root)) if str(target).startswith(str(root)) else target.name
    mod_metric = next((m for m in report.modules if m.file_path == rel), None)

    recipe_lines: list[str] = []
    mod_import = mod_metric.module_name if mod_metric else target.stem
    if classes:
        c0 = classes[0]["name"]
        recipe_lines.extend([f"from {mod_import} import {c0}", f"instance = {c0}()"])
    elif functions:
        f0 = functions[0]["name"]
        recipe_lines.extend([f"from {mod_import} import {f0}", f"result = {functions[0]['signature']}"])

    return {
        "file": rel,
        "module": mod_import,
        "mental_model": mod_doc,
        "layer": mod_metric.layer if mod_metric else "unknown",
        "metrics": {
            "loc": len(src.splitlines()),
            "fan_in": mod_metric.fan_in if mod_metric else 0,
            "fan_out": mod_metric.fan_out if mod_metric else 0,
            "instability": mod_metric.instability if mod_metric else 0.0,
            "betweenness_centrality": mod_metric.betweenness_centrality if mod_metric else 0.0,
            "pagerank": mod_metric.pagerank if mod_metric else 0.0,
        },
        "classes": classes,
        "functions": functions,
        "usage_recipe": "\n".join(recipe_lines) or f"import {mod_import}",
    }


def debug_error(error_text: str, repo_path: str | Path = ".") -> dict[str, Any]:
    """Diagnose stack traces or error messages, inspect AST anti-patterns, and draft concrete fixes."""
    root = Path(repo_path).resolve()
    tb_files = re.findall(r'File "([^"]+)", line (\d+)', error_text)
    prod_check = run_python_production_checks(root)

    root_causes: list[str] = []
    suggested_fixes: list[str] = []

    if "AttributeError" in error_text:
        m = re.search(r"'([^']+)' object has no attribute '([^']+)'", error_text)
        if m:
            root_causes.append(f"Type '{m.group(1)}' does not define attribute/method '{m.group(2)}'.")
            suggested_fixes.append(
                f"Verify initialization or protocol contract for '{m.group(1)}', or guard access with hasattr()/isinstance()."
            )
        else:
            root_causes.append("AttributeError: Missing attribute or None value dereference.")
            suggested_fixes.append("Check return types before attribute access and enforce strict Pydantic models.")
    elif "ImportError" in error_text or "ModuleNotFoundError" in error_text:
        root_causes.append("Module import failure or circular import loop detected.")
        suggested_fixes.append("Run FlowMind CYCLE_CHECK and ensure domain protocols sit in leaf modules (core/interfaces.py).")
    elif "KeyError" in error_text:
        root_causes.append("Missing dictionary key lookup without default fallback.")
        suggested_fixes.append("Replace direct dict[k] access with dict.get(k) or typed Pydantic validation.")
    else:
        root_causes.append("Runtime exception traced; inspect AST invariants and anti-patterns below.")
        suggested_fixes.append("Add defensive preconditions and regression unit test reproducing the trace.")

    anti_patterns = [
        f"{f.file_path}:{f.line} [{f.rule}] {f.message}"
        for f in prod_check.findings[:8]
    ]

    inspected_frames: list[dict[str, Any]] = []
    for fp_str, ln_str in tb_files:
        fp = Path(fp_str)
        if not fp.is_absolute():
            fp = root / fp_str
        if fp.exists():
            lines = fp.read_text(encoding="utf-8", errors="replace").splitlines()
            ln = int(ln_str)
            snippet = lines[max(0, ln - 2) : min(len(lines), ln + 2)]
            inspected_frames.append({"file": str(fp), "line": ln, "context": snippet})

    return {
        "error_input": error_text,
        "root_causes": root_causes,
        "anti_patterns_detected": anti_patterns,
        "inspected_frames": inspected_frames,
        "suggested_fixes": suggested_fixes,
    }


def guide_change(proposal: str, repo_path: str | Path = ".") -> dict[str, Any]:
    """Map a proposed change against domain layer boundaries, graph topology, and invariants."""
    root = Path(repo_path).resolve()
    report, graph = analyze_repository(root)
    bottlenecks = graph.bottlenecks(top_n=3)

    lower = proposal.lower()
    involves_infra = any(
        kw in lower for kw in ("redis", "sql", "db", "database", "nats", "cache", "http", "api", "storage")
    )

    guidance_steps: list[str] = []
    guardrails = [
        "INV-001: Keep core.* free of direct database, Redis, or network adapter imports.",
        "INV-002: Maintain zero circular import edges across the AST DiGraph.",
        "INV-003: Pass PYTHON_PRODUCTION_CHECK and ESLINT_JS_TS_CHECK gates before merge.",
    ]

    if involves_infra:
        guidance_steps.extend(
            [
                "1. Define or extend an abstract Protocol interface in 'core/interfaces.py' (never import concrete drivers in core).",
                "2. Implement the concrete infrastructure adapter inside 'adapters/' (e.g., adapters/cache.py) satisfying the Protocol.",
                "3. Wire the adapter into 'services/' via dependency injection at startup.",
                "4. Add unit tests verifying behavior with deterministic in-memory adapter parity.",
            ]
        )
    else:
        guidance_steps.extend(
            [
                "1. Identify target layer (core, services, adapters, or api) before creating modules.",
                "2. Keep new functions below McCabe cyclomatic complexity 18 and enforce strict Pydantic schemas.",
                "3. Run 'flowmind . --dry-run --fail-on-gates' to verify zero cycles and full gate compliance.",
            ]
        )

    return {
        "proposal": proposal,
        "repo": report.repo_name,
        "modules_scanned": report.modules_scanned,
        "top_bottlenecks": [
            {"module": n, "fan_in": fi, "fan_out": fo, "score": sc}
            for n, fi, fo, sc in bottlenecks
        ],
        "recommended_steps": guidance_steps,
        "invariants_to_preserve": guardrails,
    }


def synthesize_retrospective(
    report: ArchaeologyReport,
    verdict: CouncilVerdict,
    stage_num: int,
    owner: str,
) -> RetrospectiveReport:
    """Synthesize a structured 'What We Learned' retrospective for Cognitive Brain & owner credit."""
    invariants = [
        "[INV-001] Domain entities must not directly import or invoke database / storage adapters. (Scope: core.*)",
        "[INV-002] Component dependency graph must remain acyclic with zero circular import loops. (Scope: *)",
        "[INV-003] All production code must pass AST syntax, complexity budget, and lint gates. (Scope: all_mutated_files)",
    ]
    milestones = [
        f"{report.modules_scanned} modules and {report.call_boundaries} call boundaries analyzed ({len(report.dependency_cycles)} cycle(s)).",
        f"Conway author entropy H={report.repo_author_entropy:.2f} indexed across {report.commits_mined} commits.",
        f"Owner '{owner}' accredited in Cognitive Brain Stage {stage_num}.",
    ]
    summary = (
        f"During this session on '{report.repo_name}', FlowMind analyzed {report.modules_scanned} modules, "
        f"{report.call_boundaries} call boundaries, and {len(report.dependency_cycles)} circular loop(s). "
        f"The Multi-Agent Council reached {verdict.consensus_type.lower()} consensus on: '{verdict.winning_strategy}'."
    )
    return RetrospectiveReport(
        repo=report.repo_name,
        stage=f"Stage {stage_num} (FlowMind-v1.{stage_num}.0-cognitive)",
        credit_owner=owner,
        summary=summary,
        intent=verdict.developer_mental_model,
        invariants=invariants,
        ruled_out=verdict.ruled_out_dead_ends,
        takeaways=verdict.engineering_lessons,
        milestones=milestones,
    )
