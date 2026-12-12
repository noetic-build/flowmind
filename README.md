# FlowMind — Autonomous Multi-Agent Cognitive Engine

FlowMind is an invariant-guarded multi-agent software archaeology, deliberation, and refactoring engine with a deterministic Reflex Coach, Kleppmann CAS fencing, RFC 6902 state bus, Copy-on-Write (CoW) workspace rollback, production Python & ESLint verification gates, Cloudflare Worker edge gateway, and GitHub Actions learning workflows.

## Architecture (Gen 0 – Gen 4+)

- **Gen 0 (`flowmind/archaeology.py`, `flowmind/graph.py`)**:
  - AST call & import graph compilation (`DiGraph`) with Tarjan SCCs, Johnson's elementary cycle detection, Brandes' exact shortest-path betweenness centrality, power-iteration PageRank, Robert Martin package instability ($I = C_e / (C_a + C_e)$), and McCabe cyclomatic complexity.
  - Git history mining for Conway author Shannon entropy ($H = -\sum p_i \log_2 p_i$), Pielou evenness ($J = H / \log_2 N$), exponential time-decay firefighting intensity ($\sum \exp(-\lambda \Delta t_i)$ within $\le 72\text{h}$), and intent tags (`HACK`, `WORKAROUND`, `BUG_FIX`, `REFACTOR`, `TODO`, `FIXME`).
- **Gen 1 (`flowmind/council.py`)**:
  - 4-Persona, 3-Round Deliberation Council (`Dr. Aris Vance`, `Elena Rostova`, `Kaelen Cross`, `Seraphina Locke`) generating divergent theses, cross-critiques (ruling out dangerous dead ends), and a quantitative trade-off matrix.
- **Gen 2 (`flowmind/directives.py`, `flowmind/agent.py`, `flowmind/checks.py`)**:
  - Strict Pydantic `TaskDirectiveSpec` compilation (`TASK-VERDICT-<REPO>-001`).
  - 4-Phase Guarded Coding Agent (Pre-flight Audit -> AST Context Planning -> Code Synthesis -> Post-mutation Gate Verification with automatic CoW rollback on gate failure).
  - Production checks: AST syntax, domain-to-adapter import invariants (`INV-001`), acyclic topology, Python production & non-legacy AST rules, McCabe complexity budget, ESLint / V8 JS-TS production checks, and `unittest` regression suite.
- **Gen 3 (`flowmind/coach.py`, `flowmind/state_bus.py`, `flowmind/snapshot.py`)**:
  - **Deterministic Reflex Coach**: microsecond turn evaluation using $S_{\text{health}} = 0.40(S_{\text{rep}}) + 0.35(S_{\text{stag}}) + 0.25(S_{\text{cycle}})$ with SHA-256 10-turn action window, Bigram Jaccard stagnation detection ($\ge 0.85$), and period-$k$ oscillation detection.
  - **4-Step Atomic Bench Substitution**: Kleppmann monotonic CAS fencing token increment, CoW hardlink snapshot rollback, RFC 6902 JSON Patch state bus commit, and warm roster rotation across execution tiers.
- **Gen 4+ (`flowmind/brain.py`, `flowmind/providers.py`)**:
  - Cognitive Brain ledger (`.flowmind/brain.json`) and `MODEL_EVOLUTION.md` tracking learned invariants and accrediting repository owners.
  - Pluggable model carriers: `heuristic` (offline deterministic), `gemma` (local Ollama/vLLM/SGLang), `claude`, `gpt`, `gemini`, and `cloudflare` (Workers AI / Worker gateway).

## Quickstart

```bash
# Audit current repository (dry-run + all production gates + HTML report)
python3 -m flowmind.cli . --dry-run --fail-on-gates --report-html audit.html

# Developer tools
python3 -m flowmind.cli . --explain flowmind/coach.py
python3 -m flowmind.cli . --debug "AttributeError: 'NoneType' object has no attribute 'execute'"
python3 -m flowmind.cli . --guide "Add Redis cache"
python3 -m flowmind.cli . --retro FlowMind

# Start live local engine & cockpit at http://127.0.0.1:8000/dashboard
python3 -m flowmind.cli serve
```

## Cloudflare Worker Gateway (`worker/`)

Deploy and run with the `cf` CLI:

```bash
cd worker
cf dev
cf deploy
```

## GitHub Actions Workflows

- `action.yml`: Reusable composite GitHub Action (`tier`, `dry-run`, `fail-on-gates`, `repo-owner`, `report-html`, `learn`, `evolution-ledger`).
- `.github/workflows/flowmind-pr-audit.yml`: PR & push audit with artifact upload and PR summary comment.
- `.github/workflows/flowmind-cognitive-learning.yml`: Multi-repo scanning, invariant learning, and owner accreditation ledger updates.
- `.github/workflows/flowmind-ci.yml`: Unit tests, ESLint/TypeScript validation, and self-audit gates.
