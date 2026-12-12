"""Gen 2: Compile CouncilVerdict & ArchaeologyReport into strict TaskDirectiveSpec JSON."""

from __future__ import annotations

import re

from flowmind.schemas import (
    ArchaeologyReport,
    ArchitecturalInvariant,
    CouncilVerdict,
    ExecutionDirective,
    TaskDirectiveSpec,
    VerificationGate,
)


def _slug(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_").upper()
    return cleaned or "REPO"


def compile_directives(
    report: ArchaeologyReport,
    verdict: CouncilVerdict,
    sequence_num: int = 1,
) -> TaskDirectiveSpec:
    """Compile archaeology + council verdict into a schema-checked directive spec."""
    task_id = f"TASK-VERDICT-{_slug(report.repo_name)}-{sequence_num:03d}"
    title = f"Architectural Refactoring Spec: {verdict.winning_strategy}"

    invariants = [
        ArchitecturalInvariant(
            id="INV-001",
            rule="Domain entities must not directly import or invoke database / storage adapters.",
            invariant_type="IMPORT_RESTRICTION",
            enforcement_scope="core.*",
            verification_heuristic="Check AST imports of core modules for storage/db dependencies.",
            accredited_lineage="Martin Kleppmann (Bounded Domain Adapters)",
        ),
        ArchitecturalInvariant(
            id="INV-002",
            rule="Component import graph must remain acyclic across all internal modules.",
            invariant_type="ACYCLIC_DEPENDENCY",
            enforcement_scope="*",
            verification_heuristic="Run Tarjan SCC / cycle detection on AST import DiGraph.",
            accredited_lineage="NetworkX project (Aric Hagberg et al.)",
        ),
        ArchitecturalInvariant(
            id="INV-003",
            rule="All mutated and created modules must compile to valid Python AST without syntax errors.",
            invariant_type="AST_SYNTAX_VALIDITY",
            enforcement_scope="all_mutated_files",
            verification_heuristic="Parse every Python file with ast.parse() after mutation.",
            accredited_lineage="Samuel Colvin (Strict Schema & Gate Validation)",
        ),
    ]

    directives: list[ExecutionDirective] = []
    step = 1

    # Check if core/interfaces.py exists or if layer violations / decoupling call for it
    module_paths = {m.file_path.replace("\\", "/") for m in report.modules}
    has_core = any(m.layer == "core" for m in report.modules)
    if (report.layer_violations or has_core) and "core/interfaces.py" not in module_paths:
        directives.append(
            ExecutionDirective(
                step_number=step,
                action_type="CREATE_FILE",
                target_file="core/interfaces.py",
                target_symbol="ExecutionProtocol",
                instruction="Define a clean abstraction protocol 'ExecutionProtocol' with standard execute() method.",
                preconditions=["Repository path exists"],
                postconditions=["File 'core/interfaces.py' exists and exports ExecutionProtocol"],
                diff_strategy="NEW_MODULE",
            )
        )
        step += 1

    for viol in report.layer_violations:
        mod_obj = next((m for m in report.modules if m.module_name == viol.source_module), None)
        target_file = mod_obj.file_path if mod_obj else f"{viol.source_module.replace('.', '/')}.py"
        directives.append(
            ExecutionDirective(
                step_number=step,
                action_type="EXTRACT_PROTOCOL",
                target_file=target_file,
                target_symbol=viol.target_module,
                instruction=f"Decouple '{viol.source_module}' from direct '{viol.target_module}' import by injecting ExecutionProtocol.",
                preconditions=[f"'{target_file}' imports '{viol.target_module}'"],
                postconditions=[f"'{target_file}' no longer directly imports '{viol.target_module}'"],
                diff_strategy="DEPENDENCY_INVERSION",
            )
        )
        step += 1

    if not directives:
        first_file = report.modules[0].file_path if report.modules else "."
        directives.append(
            ExecutionDirective(
                step_number=1,
                action_type="AUDIT_ONLY",
                target_file=first_file,
                target_symbol="*",
                instruction="No layer leaks detected; run pre-flight invariant audit and verify all architectural gates pass.",
                preconditions=["Repository path exists"],
                postconditions=["All verification gates return PASSED"],
                diff_strategy="NO_OP_AUDIT",
            )
        )

    gates = [
        VerificationGate(
            gate_id="GATE-01",
            gate_name="AST Syntax & Symbol Audit",
            gate_type="AST_SYNTAX_CHECK",
            target="all_mutated_files",
            criteria="All modified and newly created files must compile to valid Python AST without syntax errors.",
            status="PENDING",
        ),
        VerificationGate(
            gate_id="GATE-02",
            gate_name="Domain Layer Import Invariant",
            gate_type="IMPORT_INVARIANT_CHECK",
            target="core.*",
            criteria="Zero direct imports of storage/database adapters from core domain modules.",
            status="PENDING",
        ),
        VerificationGate(
            gate_id="GATE-03",
            gate_name="Acyclic Import Topology Gate",
            gate_type="CYCLE_CHECK",
            target="*",
            criteria="Zero circular import loops across repository dependency graph.",
            status="PENDING",
        ),
        VerificationGate(
            gate_id="GATE-04",
            gate_name="Python Production & Non-Legacy Gate",
            gate_type="PYTHON_PRODUCTION_CHECK",
            target="*.py",
            criteria="Zero bare excepts, mutable defaults, eval/exec, shell=True, or legacy stdlib modules.",
            status="PENDING",
        ),
        VerificationGate(
            gate_id="GATE-05",
            gate_name="ESLint & Modern JS/TS Production Gate",
            gate_type="ESLINT_JS_TS_CHECK",
            target="*.{js,mjs,cjs,ts,tsx}",
            criteria="Zero ESLint/V8 syntax errors, no var/eval/loose-equality/XSS sinks.",
            status="PENDING",
        ),
        VerificationGate(
            gate_id="GATE-06",
            gate_name="McCabe Cyclomatic Complexity Budget",
            gate_type="COMPLEXITY_BUDGET_CHECK",
            target="*.py",
            criteria="All functions maintain McCabe cyclomatic complexity <= 18.",
            status="PENDING",
        ),
        VerificationGate(
            gate_id="GATE-07",
            gate_name="Automated Regression Test Suite",
            gate_type="TEST_SUITE_CHECK",
            target="tests",
            criteria="All repository tests (unittest/pytest) pass if present.",
            status="PENDING",
        ),
    ]

    return TaskDirectiveSpec(
        task_id=task_id,
        title=title,
        architectural_invariants=invariants,
        execution_directives=directives,
        verification_gates=gates,
    )
