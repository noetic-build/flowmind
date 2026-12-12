---
status: accepted
date: 2026-12-12
decision-makers:
  - Cosmic Souls Of Sovereignty Inc. (@new-world-arkitech)
---

# 0001: FlowMind Modular Architecture, Reflex Telemetry, and 9-Layer PRR Gate

## Context and Problem Statement

Autonomous multi-agent code analysis and refactoring pipelines require strict domain boundary enforcement, deterministic failure containment, owner attribution, and verifiable compliance with modern production engineering standards (OWASP ASVS 5.0.0, SLSA v1.2, RFC 9457, W3C Trace Context, and Google SRE PRR).

## Decision Drivers

* Prevent circular imports and core-to-storage layer leaks (`INV-001`, `INV-002`).
* Detect agent tool-retry loops, thought stagnation, and oscillating edits deterministically in microseconds while supporting pluggable LLM and Cloudflare Workers AI carriers.
* Calibrate production controls to OWASP ASVS 5.0.0 Level 2 without introducing unneeded multi-region active-active overhead.

## Considered Options

1. **Monolithic single-script analyzer** (rejected: poor boundary isolation and testability).
2. **Modular Python core + Cloudflare Worker edge gateway + 9-layer PRR evaluator** (chosen).

## Decision Outcome

Chosen option: **Modular Python core + Cloudflare Worker edge gateway + 9-layer PRR evaluator**, combining AST/Git archaeology, 4-persona Deliberation Council, CoW snapshot rollback, CAS fencing state bus, CycloneDX 1.6 SBOM generation, and production verification gates.

## Security Impact (OWASP ASVS 5.0.0)

* **Threats Addressed:** Split-brain zombie state writes (mitigated via Kleppmann monotonic CAS fencing), XSS/clickjacking/MIME sniffing on cockpit surfaces (mitigated via strict nonce CSP and OWASP Secure Headers), stack-trace information leakage (mitigated via RFC 9457 `application/problem+json`), and supply-chain opacity (mitigated via CycloneDX 1.6 SBOM and secret scanning).
* **Trust Boundaries Crossed:** Browser/CLI client -> Local HTTP Cockpit or Cloudflare Worker Edge -> Filesystem Snapshot Sandbox -> External LLM Providers.
* **Accepted Residual Risks:** Local `flowmind serve` binds to `127.0.0.1` over HTTP for local developer loopback; production edge deployments terminate TLS 1.3 on Cloudflare Workers with `Strict-Transport-Security`.
