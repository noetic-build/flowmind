"""Production-grade static analysis, ESLint / JS-TS checks, complexity budgets, and non-legacy enforcement."""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from flowmind.archaeology import SKIP_DIRS, compute_mccabe_complexity

JS_EXTENSIONS = {".js", ".mjs", ".cjs", ".jsx", ".ts", ".tsx"}

LEGACY_PYTHON_MODULES = {
    "optparse",
    "imp",
    "cgi",
    "cgitb",
    "distutils",
    "formatter",
    "asynchat",
    "asyncore",
}

UNSAFE_CALL_NAMES = {"eval", "exec"}


@dataclass
class LintFinding:
    file_path: str
    line: int
    rule: str
    severity: str
    message: str


@dataclass
class CheckResult:
    passed: bool
    skipped: bool = False
    summary: str = ""
    findings: list[LintFinding] = field(default_factory=list)


def _iter_files(root: Path, extensions: set[str]) -> list[Path]:
    return [
        path
        for path in sorted(root.rglob("*"))
        if path.is_file()
        and not any(part in SKIP_DIRS for part in path.parts)
        and path.suffix.lower() in extensions
    ]


def _check_function_node(
    node: ast.FunctionDef | ast.AsyncFunctionDef, rel: str, max_complexity: int
) -> list[LintFinding]:
    out: list[LintFinding] = []
    defaults = list(node.args.defaults) + [d for d in node.args.kw_defaults if d is not None]
    if any(isinstance(d, (ast.List, ast.Dict, ast.Set)) for d in defaults):
        out.append(
            LintFinding(rel, node.lineno, "no-mutable-default", "error", f"Function '{node.name}' uses a mutable default argument.")
        )
    cc = compute_mccabe_complexity(node)
    if cc > max_complexity:
        out.append(
            LintFinding(rel, node.lineno, "max-cyclomatic-complexity", "warning", f"Function '{node.name}' cyclomatic complexity {cc} exceeds {max_complexity}.")
        )
    return out


def _check_call_node(node: ast.Call, rel: str) -> list[LintFinding]:
    out: list[LintFinding] = []
    if isinstance(node.func, ast.Name) and node.func.id in UNSAFE_CALL_NAMES:
        out.append(LintFinding(rel, node.lineno, "no-eval-exec", "error", f"Unsafe '{node.func.id}()' detected."))
        return out
    if isinstance(node.func, ast.Attribute):
        if isinstance(node.func.value, ast.Name) and node.func.value.id == "os" and node.func.attr == "system":
            out.append(LintFinding(rel, node.lineno, "no-legacy-os-system", "error", "Legacy 'os.system()' detected; use subprocess.run(..., shell=False)."))
        if any(kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True for kw in node.keywords):
            out.append(LintFinding(rel, node.lineno, "no-shell-true", "error", "subprocess(..., shell=True) introduces command injection risk."))
    return out


def _check_import_node(node: ast.Import | ast.ImportFrom, rel: str) -> list[LintFinding]:
    out: list[LintFinding] = []
    if isinstance(node, ast.Import):
        for alias in node.names:
            top = alias.name.split(".")[0]
            if top in LEGACY_PYTHON_MODULES:
                out.append(LintFinding(rel, node.lineno, "no-legacy-stdlib", "error", f"Legacy deprecated module '{top}' imported."))
        return out

    if node.module and node.module.split(".")[0] in LEGACY_PYTHON_MODULES:
        out.append(LintFinding(rel, node.lineno, "no-legacy-stdlib", "error", f"Legacy deprecated module '{node.module}' imported."))
    if any(alias.name == "*" for alias in node.names):
        out.append(LintFinding(rel, node.lineno, "no-wildcard-import", "warning", f"Wildcard import 'from {node.module} import *' obscures AST dependency tracking."))
    return out


def _inspect_python_file(fp: Path, root: Path, max_complexity: int) -> list[LintFinding]:
    rel = str(fp.relative_to(root))
    try:
        tree = ast.parse(fp.read_text(encoding="utf-8"), filename=str(fp))
    except SyntaxError as exc:
        return [LintFinding(rel, exc.lineno or 1, "syntax-error", "error", str(exc.msg))]

    findings: list[LintFinding] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            findings.extend(_check_function_node(node, rel, max_complexity))
        elif isinstance(node, ast.ExceptHandler) and node.type is None:
            findings.append(LintFinding(rel, node.lineno, "no-bare-except", "error", "Bare 'except:' catches BaseException/SystemExit."))
        elif isinstance(node, (ast.Import, ast.ImportFrom)):
            findings.extend(_check_import_node(node, rel))
        elif isinstance(node, ast.Call):
            findings.extend(_check_call_node(node, rel))
    return findings


def run_python_production_checks(
    repo_path: str | Path,
    max_complexity: int = 18,
) -> CheckResult:
    """Run AST-level production checks: no bare except, mutable defaults, unsafe eval/exec/shell=True, legacy modules."""
    root = Path(repo_path).resolve()
    py_files = _iter_files(root, {".py"})
    findings: list[LintFinding] = []
    for fp in py_files:
        findings.extend(_inspect_python_file(fp, root, max_complexity))

    errors = sum(1 for f in findings if f.severity == "error")
    warnings = sum(1 for f in findings if f.severity == "warning")
    return CheckResult(
        passed=errors == 0,
        skipped=False,
        summary=f"Scanned {len(py_files)} Python file(s): {errors} error(s), {warnings} warning(s).",
        findings=findings,
    )


def _find_eslint_bin(root: Path) -> str | None:
    local_bin = root / "node_modules" / ".bin" / "eslint"
    return str(local_bin) if local_bin.exists() else shutil.which("eslint")


def _has_eslint_config(root: Path) -> bool:
    names = ("eslint.config.js", "eslint.config.mjs", "eslint.config.cjs", ".eslintrc", ".eslintrc.js", ".eslintrc.json", ".eslintrc.cjs")
    return any((root / n).exists() for n in names)


def _run_eslint_cli(eslint_bin: str, root: Path, js_files: list[Path]) -> list[LintFinding]:
    proc = subprocess.run(
        [eslint_bin, "--format", "json", *[str(p) for p in js_files]],
        cwd=str(root),
        capture_output=True,
        text=True,
    )
    findings: list[LintFinding] = []
    try:
        results = json.loads(proc.stdout or "[]")
        for file_res in results:
            rel = str(Path(file_res.get("filePath", "")).resolve().relative_to(root))
            for msg in file_res.get("messages", []):
                sev = "error" if msg.get("severity", 1) == 2 else "warning"
                findings.append(LintFinding(rel, int(msg.get("line", 1)), str(msg.get("ruleId") or "eslint"), sev, str(msg.get("message", ""))))
    except Exception:
        if proc.returncode != 0:
            findings.append(LintFinding(".", 1, "eslint-exec", "error", (proc.stderr or proc.stdout or "ESLint failed").strip()[:200]))
    return findings


def _strip_js_comments_and_strings(line: str) -> str:
    no_str = re.sub(r"(['\"`])(?:\\.|(?!\1).)*\1", '""', line)
    return re.sub(r"//.*$", "", no_str)


def _check_js_file_rules(fp: Path, root: Path, node_bin: str | None) -> list[LintFinding]:
    rel = str(fp.relative_to(root))
    findings: list[LintFinding] = []
    if node_bin and fp.suffix.lower() in {".js", ".mjs", ".cjs"}:
        chk = subprocess.run([node_bin, "--check", str(fp)], capture_output=True, text=True)
        if chk.returncode != 0:
            findings.append(LintFinding(rel, 1, "js-syntax-check", "error", (chk.stderr or "SyntaxError").splitlines()[0][:180]))

    try:
        text = fp.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return findings

    rules = (
        (r"\bvar\s+[A-Za-z_$]", "no-var", "Legacy 'var' declaration detected; use 'const' or 'let'."),
        (r"\b(eval|Function)\s*\(", "no-eval", "Dynamic code execution (eval / new Function) forbidden."),
        (r"(?<![=!])==(?!=)|(?<![!])!=(?!=)", "eqeqeq", "Non-strict equality ('==' or '!=') detected; enforce '===' / '!=='."),
    )
    for idx, raw_line in enumerate(text.splitlines(), start=1):
        code = _strip_js_comments_and_strings(raw_line)
        for pattern, rule, message in rules:
            if re.search(pattern, code):
                findings.append(LintFinding(rel, idx, rule, "error", message))
        if "document.write(" in code or ".innerHTML =" in code or ".innerHTML=" in code:
            findings.append(LintFinding(rel, idx, "no-xss-sink", "error", "Unsafe DOM XSS sink detected."))
    return findings


def run_eslint_and_js_checks(repo_path: str | Path) -> CheckResult:
    """Run ESLint (when configured/available) plus built-in V8 & modern ES2024+ static checks."""
    root = Path(repo_path).resolve()
    js_files = _iter_files(root, JS_EXTENSIONS)
    if not js_files:
        return CheckResult(passed=True, skipped=True, summary="No JS/TS files found; ESLint gate skipped.")

    findings: list[LintFinding] = []
    eslint_bin = _find_eslint_bin(root)
    use_eslint = bool(eslint_bin and _has_eslint_config(root))
    if use_eslint and eslint_bin:
        findings.extend(_run_eslint_cli(eslint_bin, root, js_files))

    node_bin = shutil.which("node")
    for fp in js_files:
        findings.extend(_check_js_file_rules(fp, root, node_bin))

    errors = sum(1 for f in findings if f.severity == "error")
    warnings = sum(1 for f in findings if f.severity == "warning")
    mode = "eslint+v8" if use_eslint else "v8+modern-es-rules"
    return CheckResult(
        passed=errors == 0,
        skipped=False,
        summary=f"ESLint/JS-TS ({mode}) checked {len(js_files)} file(s): {errors} error(s), {warnings} warning(s).",
        findings=findings,
    )
