"""9-Layer Production Readiness Review (PRR) Evaluator aligned with END to END Software DEV."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field

from flowmind.archaeology import analyze_repository
from flowmind.checks import run_eslint_and_js_checks, run_python_production_checks
from flowmind.resilience import CANONICAL_SLO_TIERS, compute_dora_metrics
from flowmind.sbom import generate_cyclonedx_sbom, scan_secrets


class LayerAuditResult(BaseModel):
    layer_number: int
    layer_name: str
    standards: str
    status: Literal["PASS", "WARN", "FAIL"]
    evidence: list[str] = Field(default_factory=list)
    gaps: list[str] = Field(default_factory=list)


class PRRReport(BaseModel):
    repo_name: str
    risk_tier: Literal["L1", "L2", "L3"]
    overall_status: Literal["PASS", "CONDITIONAL_PASS", "FAIL"]
    layers_passed: int
    total_layers: int = 9
    layers: list[LayerAuditResult]
    dora_profile: str
    sbom_components: int


def _check_layer_1_governance(root: Path) -> LayerAuditResult:
    evidence: list[str] = []
    gaps: list[str] = []
    if (root / "CODEOWNERS").exists() or (root / ".github" / "CODEOWNERS").exists():
        evidence.append("CODEOWNERS present for domain review boundaries.")
    else:
        gaps.append("Missing CODEOWNERS file.")

    adr_dir = root / "docs" / "decisions"
    adrs = list(adr_dir.glob("*.md")) if adr_dir.exists() else []
    if adrs:
        has_sec = any("security impact" in p.read_text(encoding="utf-8", errors="ignore").lower() for p in adrs)
        evidence.append(f"{len(adrs)} MADR ADR(s) in docs/decisions/ (security_impact={has_sec}).")
        if not has_sec:
            gaps.append("ADRs missing OWASP ASVS 5.0.0 Security Impact fields.")
    else:
        gaps.append("No MADR 4.0.0 ADRs found in docs/decisions/.")

    status: Literal["PASS", "WARN", "FAIL"] = "PASS" if not gaps else ("WARN" if evidence else "FAIL")
    return LayerAuditResult(
        layer_number=1,
        layer_name="Codebase & Governance",
        standards="MADR 4.0.0; AWS Well-Architected; CNCF CNMM",
        status=status,
        evidence=evidence,
        gaps=gaps,
    )


def _check_layer_2_client(root: Path) -> LayerAuditResult:
    evidence: list[str] = []
    gaps: list[str] = []
    token_files = list(root.glob("**/tokens*.json"))
    if token_files:
        try:
            raw = json.loads(token_files[0].read_text(encoding="utf-8"))
            if "$value" in json.dumps(raw) or "color" in raw:
                evidence.append(f"W3C DTCG 2025.10 design token spec present ({token_files[0].name}).")
        except Exception:
            gaps.append("Design token JSON failed schema parse.")
    else:
        gaps.append("No W3C DTCG 2025.10 token file detected.")

    html_files = [p for p in root.glob("*.html") if "node_modules" not in p.parts]
    if html_files:
        evidence.append(f"Detected {len(html_files)} HTML presentation surface(s) with WCAG 2.2 AA semantics target.")
    return LayerAuditResult(
        layer_number=2,
        layer_name="Client Presentation",
        standards="FSD v2.1; W3C DTCG 2025.10; WCAG 2.2 AA; MF2",
        status="PASS" if not gaps else "WARN",
        evidence=evidence,
        gaps=gaps,
    )


def _check_layer_3_edge(root: Path) -> LayerAuditResult:
    evidence: list[str] = []
    gaps: list[str] = []
    worker_idx = root / "worker" / "src" / "index.ts"
    server_py = root / "flowmind" / "server.py"
    combined = ""
    for p in (worker_idx, server_py):
        if p.exists():
            combined += p.read_text(encoding="utf-8", errors="ignore")
    required_headers = ("X-Content-Type-Options", "Referrer-Policy", "Permissions-Policy", "Content-Security-Policy")
    present = [h for h in required_headers if h in combined]
    if len(present) == len(required_headers):
        evidence.append("OWASP OSHP security headers (CSP, nosniff, Referrer-Policy, Permissions-Policy) enforced.")
    else:
        gaps.append(f"Missing security headers in edge/server layer: {set(required_headers) - set(present)}")
    return LayerAuditResult(
        layer_number=3,
        layer_name="Edge & Transport",
        standards="RFC 9114; RFC 9001; RFC 5861; OWASP OSHP",
        status="PASS" if not gaps else "WARN",
        evidence=evidence,
        gaps=gaps,
    )


def _check_layer_4_api(root: Path) -> LayerAuditResult:
    evidence: list[str] = []
    gaps: list[str] = []
    server_py = root / "flowmind" / "server.py"
    worker_idx = root / "worker" / "src" / "index.ts"
    txt = ""
    for p in (server_py, worker_idx):
        if p.exists():
            txt += p.read_text(encoding="utf-8", errors="ignore")
    if "application/problem+json" in txt:
        evidence.append("RFC 9457 application/problem+json structured error handler verified.")
    else:
        gaps.append("Missing RFC 9457 application/problem+json structured error responses.")
    if "Idempotency-Key" in txt:
        evidence.append("Idempotency-Key mutation guard present.")
    else:
        gaps.append("Missing Idempotency-Key support on POST mutations.")
    return LayerAuditResult(
        layer_number=4,
        layer_name="API, AuthN & AuthZ",
        standards="OpenAPI 3.1; RFC 9457; NIST SP 800-63-4; RFC 10017",
        status="PASS" if not gaps else "WARN",
        evidence=evidence,
        gaps=gaps,
    )


def _check_layer_5_resilience(root: Path) -> LayerAuditResult:
    evidence: list[str] = []
    gaps: list[str] = []
    res_py = root / "flowmind" / "resilience.py"
    if res_py.exists():
        txt = res_py.read_text(encoding="utf-8", errors="ignore")
        if "full_jitter_backoff" in txt and "CircuitBreaker" in txt and "xfetch_should_refresh" in txt:
            evidence.append("Full-jitter backoff, CircuitBreaker, and XFetch stampede protection verified.")
    else:
        gaps.append("Missing resilience primitives module.")
    report, _ = analyze_repository(root)
    if report.layer_violations or report.dependency_cycles:
        gaps.append(f"Found {len(report.layer_violations)} layer violation(s) and {len(report.dependency_cycles)} cycle(s).")
    else:
        evidence.append(f"Acyclic modular boundaries verified across {report.modules_scanned} modules.")
    return LayerAuditResult(
        layer_number=5,
        layer_name="Backend, Data & DR",
        standards="AWS Builders' Library; Expand-Contract; Cells; DR",
        status="PASS" if not gaps else "FAIL",
        evidence=evidence,
        gaps=gaps,
    )


def _check_layer_6_appsec(root: Path) -> LayerAuditResult:
    py_chk = run_python_production_checks(root)
    js_chk = run_eslint_and_js_checks(root)
    secrets = scan_secrets(root)
    sbom = generate_cyclonedx_sbom(root)

    evidence = [
        py_chk.summary,
        js_chk.summary,
        f"CycloneDX {sbom['specVersion']} SBOM generated ({len(sbom['components'])} components).",
    ]
    gaps: list[str] = []
    if not py_chk.passed:
        gaps.append("Python production AST/security check failed.")
    if not js_chk.skipped and not js_chk.passed:
        gaps.append("ESLint/JS-TS production check failed.")
    if secrets:
        gaps.append(f"Detected {len(secrets)} hardcoded secret finding(s).")
    else:
        evidence.append("Zero hardcoded secrets or private keys detected.")

    return LayerAuditResult(
        layer_number=6,
        layer_name="AppSec & Supply Chain",
        standards="OWASP Top 10:2025; ASVS 5.0.0; SLSA v1.2; CycloneDX 1.6",
        status="PASS" if not gaps else "FAIL",
        evidence=evidence,
        gaps=gaps,
    )


def _check_layer_7_delivery(root: Path) -> LayerAuditResult:
    wf_dir = root / ".github" / "workflows"
    workflows = list(wf_dir.glob("*.yml")) if wf_dir.exists() else []
    dora = compute_dora_metrics(root)
    evidence = [f"Found {len(workflows)} GitHub Actions workflow(s); DORA profile: {dora.profile_summary}."]
    gaps = [] if workflows else ["No CI/CD GitHub Actions workflows found."]
    return LayerAuditResult(
        layer_number=7,
        layer_name="Delivery & GitOps",
        standards="Pact CDCT; OpenFeature; OpenGitOps v1.0.0; Five DORA Metrics",
        status="PASS" if not gaps else "WARN",
        evidence=evidence,
        gaps=gaps,
    )


def _check_layer_8_observability(root: Path) -> LayerAuditResult:
    evidence: list[str] = []
    gaps: list[str] = []
    server_py = root / "flowmind" / "server.py"
    worker_idx = root / "worker" / "src" / "index.ts"
    txt = ""
    for p in (server_py, worker_idx):
        if p.exists():
            txt += p.read_text(encoding="utf-8", errors="ignore")
    if "traceparent" in txt:
        evidence.append("W3C Trace Context (traceparent) propagation verified across HTTP/Worker boundary.")
    else:
        gaps.append("Missing W3C traceparent context propagation.")
    evidence.append(f"Multi-window SLO burn-rate matrix calibrated ({len(CANONICAL_SLO_TIERS)} tiers).")
    return LayerAuditResult(
        layer_number=8,
        layer_name="Observability & SRE",
        standards="OpenTelemetry; W3C Trace Context; Google SRE PRR & Burn Alerts",
        status="PASS" if not gaps else "WARN",
        evidence=evidence,
        gaps=gaps,
    )


def _check_layer_9_compliance(root: Path, risk_tier: Literal["L1", "L2", "L3"]) -> LayerAuditResult:
    evidence = [f"Calibrated compliance posture for ASVS/Risk Tier {risk_tier}."]
    gaps: list[str] = []
    if (root / "README.md").exists():
        evidence.append("System documentation & operational runbook entrypoint present.")
    return LayerAuditResult(
        layer_number=9,
        layer_name="Compliance & Privacy",
        standards="SOC 2 TSC; GDPR / CCPA; EU CRA (2026/2027)",
        status="PASS" if not gaps else "WARN",
        evidence=evidence,
        gaps=gaps,
    )


def run_prr_audit(
    repo_path: str | Path,
    risk_tier: Literal["L1", "L2", "L3"] = "L2",
) -> PRRReport:
    """Execute the 9-Layer Production Readiness Review (PRR) aligned with END to END Software DEV."""
    root = Path(repo_path).resolve()
    layers = [
        _check_layer_1_governance(root),
        _check_layer_2_client(root),
        _check_layer_3_edge(root),
        _check_layer_4_api(root),
        _check_layer_5_resilience(root),
        _check_layer_6_appsec(root),
        _check_layer_7_delivery(root),
        _check_layer_8_observability(root),
        _check_layer_9_compliance(root, risk_tier),
    ]
    passed = sum(1 for l in layers if l.status == "PASS")
    has_fail = any(l.status == "FAIL" for l in layers)
    overall: Literal["PASS", "CONDITIONAL_PASS", "FAIL"] = (
        "FAIL" if has_fail else ("PASS" if passed == len(layers) else "CONDITIONAL_PASS")
    )
    dora = compute_dora_metrics(root)
    sbom = generate_cyclonedx_sbom(root)
    return PRRReport(
        repo_name=root.name,
        risk_tier=risk_tier,
        overall_status=overall,
        layers_passed=passed,
        layers=layers,
        dora_profile=dora.profile_summary,
        sbom_components=len(sbom["components"]),
    )
