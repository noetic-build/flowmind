"""Gen 0: Repository Archaeology (AST call/dependency graphs, git churn, Conway entropy, intent tags)."""

from __future__ import annotations

import ast
import math
import re
import subprocess
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from flowmind.graph import DiGraph
from flowmind.schemas import (
    ArchaeologyReport,
    ChurnHotspot,
    IntentTagHit,
    LayerViolation,
    ModuleMetrics,
)

SKIP_DIRS = {
    ".git",
    "__pycache__",
    ".venv",
    "venv",
    "node_modules",
    ".flowmind",
    ".mypy_cache",
    ".pytest_cache",
    "dist",
    "build",
}

INTENT_RE = re.compile(r"\b(HACK|WORKAROUND|BUG_FIX|REFACTOR|TODO|FIXME)\b")

STORAGE_IMPORTS = {
    "sqlite3",
    "psycopg2",
    "psycopg",
    "pymysql",
    "pymongo",
    "sqlalchemy",
    "redis",
    "nats",
    "boto3",
    "motor",
}


def compute_shannon_entropy(counts: Counter[str]) -> float:
    """Compute Conway author Shannon entropy H = -sum(p_i * log2(p_i))."""
    total = sum(counts.values())
    if total <= 0 or len(counts) <= 1:
        return 0.0
    entropy = 0.0
    for c in counts.values():
        if c > 0:
            p = c / total
            entropy -= p * math.log2(p)
    return round(entropy, 3)


def compute_pielou_evenness(entropy: float, unique_authors: int) -> float:
    """Normalized Shannon evenness J = H / log2(N) in [0, 1]."""
    if unique_authors <= 1:
        return 1.0
    max_h = math.log2(unique_authors)
    if max_h <= 0.0:
        return 1.0
    return round(min(1.0, max(0.0, entropy / max_h)), 4)


def compute_mccabe_complexity(node: ast.AST) -> int:
    """Compute McCabe cyclomatic complexity for an AST function/module."""
    complexity = 1
    for child in ast.walk(node):
        if isinstance(
            child,
            (
                ast.If,
                ast.While,
                ast.For,
                ast.AsyncFor,
                ast.ExceptHandler,
                ast.With,
                ast.AsyncWith,
                ast.IfExp,
                ast.Assert,
            ),
        ):
            complexity += 1
        elif isinstance(child, ast.BoolOp):
            complexity += max(0, len(child.values) - 1)
        elif isinstance(child, ast.comprehension):
            complexity += 1 + len(child.ifs)
        elif hasattr(ast, "match_case") and isinstance(child, ast.match_case):
            complexity += 1
    return complexity


def classify_layer(rel_path: str) -> str:
    parts = [p.lower() for p in Path(rel_path).parts]
    joined = "/".join(parts)
    if any(p in ("tests", "test") for p in parts) or Path(rel_path).name.startswith("test_"):
        return "tests"
    if any(p in ("core", "domain", "models", "entities") for p in parts):
        return "core"
    if any(p in ("adapters", "storage", "db", "infra", "repositories") for p in parts):
        return "adapters"
    if any(p in ("services", "usecases", "application") for p in parts):
        return "services"
    if any(p in ("api", "routes", "controllers", "handlers", "cli") for p in parts):
        return "api"
    if "db" in joined or "storage" in joined:
        return "adapters"
    return "unknown"


def _module_name_from_path(root: Path, file_path: Path) -> str:
    rel = file_path.relative_to(root)
    parts = list(rel.parts)
    if parts[-1] == "__init__.py":
        parts = parts[:-1]
    else:
        parts[-1] = parts[-1][:-3]
    return ".".join(parts) if parts else root.name


def _resolve_relative_import(current_mod: str, module: str | None, level: int, is_pkg: bool) -> str:
    if level == 0:
        return module or ""
    parts = current_mod.split(".")
    if not is_pkg and parts:
        parts = parts[:-1]
    up = level - 1
    if up > 0:
        parts = parts[:-up] if up <= len(parts) else []
    if module:
        parts.extend(module.split("."))
    return ".".join(p for p in parts if p)


def _iter_python_files(root: Path) -> list[Path]:
    files: list[Path] = []
    for path in sorted(root.rglob("*.py")):
        if any(part in SKIP_DIRS for part in path.parts):
            continue
        files.append(path)
    return files


class _CallAndImportVisitor(ast.NodeVisitor):
    def __init__(self, current_mod: str, is_pkg: bool) -> None:
        self.current_mod = current_mod
        self.is_pkg = is_pkg
        self.imports: list[str] = []
        self.calls: list[str] = []
        self.classes: list[tuple[str, int, int]] = []  # (name, methods_count, loc)
        self.functions: list[str] = []
        self._in_class = False

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self.imports.append(alias.name)
        self.generic_visit(node)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        resolved = _resolve_relative_import(
            self.current_mod, node.module, node.level, self.is_pkg
        )
        if resolved:
            self.imports.append(resolved)
        self.generic_visit(node)

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        methods = sum(
            1 for item in node.body if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
        )
        loc = (node.end_lineno or node.lineno) - node.lineno + 1
        self.classes.append((node.name, methods, loc))
        prev = self._in_class
        self._in_class = True
        self.generic_visit(node)
        self._in_class = prev

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        if not self._in_class:
            self.functions.append(node.name)
        self.generic_visit(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
        if not self._in_class:
            self.functions.append(node.name)
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        name = _extract_call_name(node.func)
        if name:
            self.calls.append(name)
        self.generic_visit(node)


def _extract_call_name(node: ast.AST) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _extract_call_name(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    return None


def _mine_git_history(root: Path, max_commits: int = 100) -> tuple[int, float, list[ChurnHotspot], list[IntentTagHit]]:
    git_dir = root / ".git"
    if not git_dir.exists():
        try:
            probe = subprocess.run(
                ["git", "-C", str(root), "rev-parse", "--is-inside-work-tree"],
                capture_output=True,
                text=True,
            )
            if probe.returncode != 0:
                return 0, 0.0, [], []
        except FileNotFoundError:
            return 0, 0.0, [], []

    try:
        proc = subprocess.run(
            [
                "git",
                "-C",
                str(root),
                "log",
                f"-n{max_commits}",
                "--format=__COMMIT__|%H|%an|%aI|%s",
                "--name-only",
            ],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return 0, 0.0, [], []
    if proc.returncode != 0:
        return 0, 0.0, [], []

    commits_mined = 0
    repo_authors: Counter[str] = Counter()
    file_authors: dict[str, Counter[str]] = defaultdict(Counter)
    file_timestamps: dict[str, list[datetime]] = defaultdict(list)
    file_commits: Counter[str] = Counter()
    commit_tags: list[IntentTagHit] = []

    curr_author = "unknown"
    curr_dt: datetime | None = None
    curr_msg = ""

    for raw_line in proc.stdout.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("__COMMIT__|"):
            parts = line.split("|", 4)
            if len(parts) == 5:
                commits_mined += 1
                curr_author = parts[2] or "unknown"
                repo_authors[curr_author] += 1
                try:
                    curr_dt = datetime.fromisoformat(parts[3])
                except ValueError:
                    curr_dt = None
                curr_msg = parts[4]
                match = INTENT_RE.search(curr_msg)
                if match:
                    commit_tags.append(
                        IntentTagHit(
                            tag=match.group(1),  # type: ignore[arg-type]
                            file_path="<git-commit>",
                            line=0,
                            source="commit",
                            excerpt=curr_msg[:140],
                        )
                    )
        else:
            file_commits[line] += 1
            file_authors[line][curr_author] += 1
            if curr_dt is not None:
                file_timestamps[line].append(curr_dt)

    hotspots: list[ChurnHotspot] = []
    decay_lambda = math.log(2.0) / 24.0  # 24-hour half-life
    for fp, count in file_commits.most_common(15):
        times = sorted(file_timestamps[fp])
        bursts = 0
        intensity = 0.0
        for i in range(1, len(times)):
            delta_hours = max(0.0, (times[i] - times[i - 1]).total_seconds() / 3600.0)
            if delta_hours <= 72.0:
                bursts += 1
                intensity += math.exp(-decay_lambda * delta_hours)
        entropy = compute_shannon_entropy(file_authors[fp])
        unique_cnt = len(file_authors[fp])
        hotspots.append(
            ChurnHotspot(
                file_path=fp,
                commit_count=count,
                unique_authors=unique_cnt,
                author_entropy=entropy,
                pielou_evenness=compute_pielou_evenness(entropy, unique_cnt),
                firefighting_bursts=bursts,
                firefighting_intensity=round(intensity, 4),
            )
        )

    return commits_mined, compute_shannon_entropy(repo_authors), hotspots, commit_tags


def _resolve_internal_target(imp: str, internal_modules: set[str]) -> str | None:
    if imp in internal_modules:
        return imp
    parts = imp.split(".")
    while len(parts) > 1:
        parts.pop()
        candidate = ".".join(parts)
        if candidate in internal_modules:
            return candidate
    return None


def _scan_source_comments(lines: list[str], rel: str) -> list[IntentTagHit]:
    hits: list[IntentTagHit] = []
    for idx, line in enumerate(lines, start=1):
        m = INTENT_RE.search(line)
        if m and ("#" in line or '"""' in line or "'''" in line):
            hits.append(
                IntentTagHit(
                    tag=m.group(1),  # type: ignore[arg-type]
                    file_path=rel,
                    line=idx,
                    source="comment",
                    excerpt=line.strip()[:140],
                )
            )
    return hits


def _parse_repo_files(
    root: Path, py_files: list[Path], file_to_mod: dict[Path, str], graph: DiGraph
) -> tuple[dict[Path, tuple[_CallAndImportVisitor, list[str], int]], dict[str, str], list[IntentTagHit]]:
    parsed_cache: dict[Path, tuple[_CallAndImportVisitor, list[str], int]] = {}
    symbol_to_mod: dict[str, str] = {}
    intent_tags: list[IntentTagHit] = []

    for fp in py_files:
        mod = file_to_mod[fp]
        rel = str(fp.relative_to(root))
        graph.add_node(mod, file_path=rel)
        try:
            src = fp.read_text(encoding="utf-8")
            tree = ast.parse(src, filename=str(fp))
        except (OSError, UnicodeDecodeError, SyntaxError):
            continue

        lines = src.splitlines()
        intent_tags.extend(_scan_source_comments(lines, rel))
        visitor = _CallAndImportVisitor(mod, is_pkg=(fp.name == "__init__.py"))
        visitor.visit(tree)
        fn_cc = [
            compute_mccabe_complexity(n)
            for n in ast.walk(tree)
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))
        ]
        parsed_cache[fp] = (visitor, lines, max(fn_cc) if fn_cc else 1)
        for cls_name, _, _ in visitor.classes:
            symbol_to_mod[cls_name] = mod
        for fn_name in visitor.functions:
            symbol_to_mod[fn_name] = mod

    return parsed_cache, symbol_to_mod, intent_tags


def _god_class_reasons(visitor: _CallAndImportVisitor, line_count: int, unique_imports: list[str]) -> list[str]:
    reasons = [
        f"Class {cls_name} ({method_count} methods, {cls_loc} LOC)"
        for cls_name, method_count, cls_loc in visitor.classes
        if method_count >= 10 or cls_loc >= 200
    ]
    if line_count >= 400:
        reasons.append(f"Module size {line_count} LOC >= 400")
    if len(unique_imports) >= 12:
        reasons.append(f"High import fan-out ({len(unique_imports)} imports)")
    return reasons


def _detect_layer_violations(
    modules_metrics: list[ModuleMetrics],
    internal_modules: set[str],
    mod_layer_map: dict[str, str],
) -> list[LayerViolation]:
    violations: list[LayerViolation] = []
    for m in modules_metrics:
        if m.layer != "core":
            continue
        for imp in m.imports:
            root_pkg = imp.split(".")[0].lower()
            target_mod = _resolve_internal_target(imp, internal_modules)
            target_layer = mod_layer_map.get(target_mod, "unknown") if target_mod else "external"
            if root_pkg in STORAGE_IMPORTS or target_layer == "adapters" or "db" in imp.lower() or "storage" in imp.lower():
                violations.append(
                    LayerViolation(
                        source_module=m.module_name,
                        target_module=imp,
                        source_layer="core",
                        target_layer=target_layer,
                        reason=f"Core domain module '{m.module_name}' directly imports storage/adapter '{imp}' (violates INV-001).",
                    )
                )
    return violations


def analyze_repository(
    repo_path: str | Path,
    repo_owner: str = "Unknown",
    max_commits: int = 100,
) -> tuple[ArchaeologyReport, DiGraph]:
    """Run Gen 0 repository archaeology and compile AST dependency/call graphs."""
    root = Path(repo_path).resolve()
    py_files = _iter_python_files(root)
    file_to_mod = {fp: _module_name_from_path(root, fp) for fp in py_files}
    internal_modules = set(file_to_mod.values())

    graph = DiGraph()
    parsed_cache, symbol_to_mod, intent_tags = _parse_repo_files(root, py_files, file_to_mod, graph)

    import_edges: set[tuple[str, str]] = set()
    call_edges: set[tuple[str, str]] = set()
    mod_layer_map: dict[str, str] = {}
    modules_metrics: list[ModuleMetrics] = []

    for fp, (visitor, lines, max_cc) in parsed_cache.items():
        mod = file_to_mod[fp]
        rel = str(fp.relative_to(root))
        layer = classify_layer(rel)
        mod_layer_map[mod] = layer

        unique_imports = sorted(set(visitor.imports))
        for imp in unique_imports:
            target = _resolve_internal_target(imp, internal_modules)
            if target and target != mod:
                graph.add_edge(mod, target, kind="import")
                import_edges.add((mod, target))

        internal_calls: list[str] = []
        for call in visitor.calls:
            target_mod = symbol_to_mod.get(call.split(".")[-1])
            if target_mod and target_mod != mod:
                call_edges.add((mod, target_mod))
                internal_calls.append(f"{target_mod}.{call.split('.')[-1]}")
            else:
                internal_calls.append(call)

        god_reasons = _god_class_reasons(visitor, len(lines), unique_imports)
        modules_metrics.append(
            ModuleMetrics(
                module_name=mod,
                file_path=rel,
                loc=len(lines),
                classes=[c[0] for c in visitor.classes],
                functions=visitor.functions,
                imports=unique_imports,
                internal_calls=sorted(set(internal_calls)),
                max_cyclomatic_complexity=max_cc,
                layer=layer,  # type: ignore[arg-type]
                is_god_class_candidate=bool(god_reasons),
                god_class_reasons=god_reasons,
            )
        )

    bc_scores = graph.betweenness_centrality(normalized=True)
    pr_scores = graph.pagerank()
    for m in modules_metrics:
        m.fan_in = graph.in_degree(m.module_name)
        m.fan_out = graph.out_degree(m.module_name)
        m.instability = graph.instability(m.module_name)
        m.betweenness_centrality = bc_scores.get(m.module_name, 0.0)
        m.pagerank = pr_scores.get(m.module_name, 0.0)

    layer_violations = _detect_layer_violations(modules_metrics, internal_modules, mod_layer_map)
    cycles = graph.simple_cycles(max_cycles=25)
    commits_mined, repo_entropy, hotspots, commit_tags = _mine_git_history(root, max_commits=max_commits)
    all_tags = intent_tags + commit_tags
    call_boundary_count = len(import_edges) + len(call_edges)

    report = ArchaeologyReport(
        repo_name=root.name,
        repo_path=str(root),
        repo_owner=repo_owner,
        modules_scanned=len(modules_metrics),
        call_boundaries=call_boundary_count,
        import_edges=sorted(import_edges),
        call_edges=sorted(call_edges),
        dependency_cycles=cycles,
        modules=modules_metrics,
        layer_violations=layer_violations,
        commits_mined=commits_mined,
        repo_author_entropy=repo_entropy,
        churn_hotspots=hotspots,
        intent_tags=all_tags,
    )
    return report, graph
