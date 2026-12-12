"""Comprehensive unit and integration test suite for FlowMind."""

from __future__ import annotations

import json
import math
import random
import subprocess
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from collections import Counter
from pathlib import Path

from flowmind.agent import CodingAgent
from flowmind.archaeology import (
    analyze_repository,
    compute_pielou_evenness,
    compute_shannon_entropy,
)
from flowmind.brain import CognitiveBrain
from flowmind.checks import run_eslint_and_js_checks, run_python_production_checks
from flowmind.coach import ReflexCoach, bigram_jaccard
from flowmind.council import DeliberationCouncil
from flowmind.directives import compile_directives
from flowmind.engine import run_flowmind_pipeline
from flowmind.graph import DiGraph
from flowmind.prr import run_prr_audit
from flowmind.resilience import (
    CircuitBreaker,
    CircuitBreakerOpenError,
    evaluate_slo_burn,
    full_jitter_backoff,
    parse_or_mint_traceparent,
    xfetch_should_refresh,
)
from flowmind.sbom import generate_cyclonedx_sbom, scan_secrets
from flowmind.server import serve_cockpit
from flowmind.snapshot import SnapshotManager
from flowmind.state_bus import (
    CASStateBus,
    JsonPatchError,
    StaleFencingTokenError,
    apply_json_patch,
)
from flowmind.tools import debug_error, explain_module, guide_change


class TestGraphAndMathAlgorithms(unittest.TestCase):
    def test_brandes_betweenness_and_pagerank_and_cycles(self) -> None:
        g = DiGraph()
        # Bridge topology: a -> b -> c -> d, plus cycle c -> b
        g.add_edge("a", "b")
        g.add_edge("b", "c")
        g.add_edge("c", "d")
        g.add_edge("c", "b")

        bc = g.betweenness_centrality(normalized=True)
        # b and c lie on shortest paths a->d
        self.assertGreater(bc["b"], bc["a"])
        self.assertGreater(bc["c"], bc["d"])

        pr = g.pagerank()
        self.assertAlmostEqual(sum(pr.values()), 1.0, places=3)
        self.assertGreater(pr["b"], pr["a"])

        cycles = g.simple_cycles()
        self.assertEqual(cycles, [["b", "c"]])
        self.assertEqual(g.instability("a"), 1.0)
        self.assertEqual(g.instability("d"), 0.0)

    def test_exact_brandes_and_pagerank_stochastic_conservation(self) -> None:
        # Exact directed path a -> b -> c: C_B(b) = 1 / ((3-1)*(3-2)) = 0.5
        path_g = DiGraph()
        path_g.add_edge("a", "b")
        path_g.add_edge("b", "c")
        bc_path = path_g.betweenness_centrality(normalized=True)
        self.assertAlmostEqual(bc_path["b"], 0.5, places=6)
        self.assertEqual(bc_path["a"], 0.0)
        self.assertEqual(bc_path["c"], 0.0)

        # Rotational symmetry on 3-cycle + isolated dangling node
        sym_g = DiGraph()
        sym_g.add_edge("x", "y")
        sym_g.add_edge("y", "z")
        sym_g.add_edge("z", "x")
        sym_g.add_node("dangling")
        pr = sym_g.pagerank()
        self.assertAlmostEqual(sum(pr.values()), 1.0, places=4)
        self.assertAlmostEqual(pr["x"], pr["y"], places=5)
        self.assertAlmostEqual(pr["y"], pr["z"], places=5)
        self.assertGreater(pr["x"], pr["dangling"])

    def test_shannon_entropy_and_pielou_evenness(self) -> None:
        self.assertEqual(compute_shannon_entropy(Counter({"alice": 10})), 0.0)
        uniform = Counter({"alice": 5, "bob": 5, "carol": 5, "dave": 5})
        h = compute_shannon_entropy(uniform)
        self.assertAlmostEqual(h, 2.0, places=3)
        self.assertAlmostEqual(compute_pielou_evenness(h, 4), 1.0, places=3)
        skewed = Counter({"alice": 99, "bob": 1})
        hs = compute_shannon_entropy(skewed)
        self.assertGreater(hs, 0.0)
        self.assertLess(compute_pielou_evenness(hs, 2), 0.15)


class TestGen0ArchaeologyAndProductionChecks(unittest.TestCase):
    def test_archaeology_detects_layer_violations_cycles_and_intent_tags(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "core").mkdir()
            (root / "core" / "__init__.py").write_text("", encoding="utf-8")
            (root / "core" / "domain.py").write_text(
                "# HACK: direct db access\nimport sqlite3\n\ndef run():\n    return sqlite3.connect(':memory:')\n",
                encoding="utf-8",
            )
            (root / "services").mkdir()
            (root / "services" / "__init__.py").write_text("", encoding="utf-8")
            (root / "services" / "a.py").write_text("import services.b\n", encoding="utf-8")
            (root / "services" / "b.py").write_text("import services.a\n", encoding="utf-8")

            report, graph = analyze_repository(root, repo_owner="tester")
            self.assertEqual(report.modules_scanned, 5)
            self.assertEqual(len(report.layer_violations), 1)
            self.assertEqual(report.layer_violations[0].target_module, "sqlite3")
            self.assertTrue(len(report.dependency_cycles) >= 1)
            self.assertTrue(any(t.tag == "HACK" for t in report.intent_tags))
            self.assertIn("flowchart LR", graph.to_mermaid())

    def test_git_conway_entropy_and_firefighting_bursts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init"], cwd=tmp, check=True, capture_output=True)
            f = root / "app.py"
            for idx, (author, email, ts) in enumerate(
                [
                    ("Alice", "a@ex.com", "2026-12-01T10:00:00+00:00"),
                    ("Bob", "b@ex.com", "2026-12-01T12:00:00+00:00"),
                    ("Alice", "a@ex.com", "2026-12-01T15:00:00+00:00"),
                ]
            ):
                f.write_text(f"x = {idx}\n", encoding="utf-8")
                subprocess.run(["git", "add", "app.py"], cwd=tmp, check=True, capture_output=True)
                subprocess.run(
                    [
                        "git",
                        "-c",
                        f"user.name={author}",
                        "-c",
                        f"user.email={email}",
                        "commit",
                        "-m",
                        "BUG_FIX: patch",
                        "--date",
                        ts,
                    ],
                    cwd=tmp,
                    check=True,
                    capture_output=True,
                    env={"GIT_AUTHOR_DATE": ts, "GIT_COMMITTER_DATE": ts, "PATH": "/usr/bin:/bin"},
                )
            report, _ = analyze_repository(root)
            self.assertEqual(report.commits_mined, 3)
            self.assertGreater(report.repo_author_entropy, 0.8)
            self.assertEqual(report.churn_hotspots[0].firefighting_bursts, 2)
            expected_intensity = round(math.exp(-(math.log(2.0) / 24.0) * 2.0) + math.exp(-(math.log(2.0) / 24.0) * 3.0), 4)
            self.assertAlmostEqual(report.churn_hotspots[0].firefighting_intensity, expected_intensity, places=3)

    def test_python_and_eslint_production_checks(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "bad.py").write_text(
                "import optparse\ndef f(x=[]):\n    try:\n        eval('1+1')\n    except:\n        pass\n",
                encoding="utf-8",
            )
            (root / "bad.js").write_text(
                "var x = 1;\nif (x == '1') { eval('alert(1)'); }\n",
                encoding="utf-8",
            )
            py_res = run_python_production_checks(root)
            self.assertFalse(py_res.passed)
            py_rules = {f.rule for f in py_res.findings}
            self.assertTrue({"no-legacy-stdlib", "no-mutable-default", "no-bare-except", "no-eval-exec"} <= py_rules)

            js_res = run_eslint_and_js_checks(root)
            self.assertFalse(js_res.passed)
            js_rules = {f.rule for f in js_res.findings}
            self.assertTrue({"no-var", "eqeqeq", "no-eval"} <= js_rules)


class TestGen3CoachCASBusAndSnapshots(unittest.TestCase):
    def test_rfc6902_patch_and_atomic_test_failure(self) -> None:
        doc = {"ast": {"state": "INIT"}, "milestones": ["m1"]}
        patched = apply_json_patch(
            doc,
            [
                {"op": "test", "path": "/ast/state", "value": "INIT"},
                {"op": "replace", "path": "/ast/state", "value": "READY"},
                {"op": "add", "path": "/milestones/-", "value": "m2"},
            ],
        )
        self.assertEqual(patched["ast"]["state"], "READY")
        self.assertEqual(patched["milestones"], ["m1", "m2"])
        self.assertEqual(doc["ast"]["state"], "INIT")

        with self.assertRaises(JsonPatchError):
            apply_json_patch(doc, [{"op": "test", "path": "/ast/state", "value": "WRONG"}])

    def test_kleppmann_cas_fencing_blocks_zombie_writes(self) -> None:
        bus = CASStateBus(initial_token=100)
        new_tok = bus.acquire_next_fencing_token()
        self.assertEqual(new_tok, 101)
        with self.assertRaises(StaleFencingTokenError):
            bus.commit_patch(100, [{"op": "replace", "path": "/ast/state", "value": "ZOMBIE"}])
        state = bus.commit_patch(101, [{"op": "replace", "path": "/ast/state", "value": "VALID"}])
        self.assertEqual(state["ast"]["state"], "VALID")

    def test_cow_snapshot_rollback_speed_and_integrity(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            target = root / "module.py"
            target.write_text("VALUE = 1\n", encoding="utf-8")
            mgr = SnapshotManager(root)
            snap = mgr.create_snapshot("s1")

            # Mutate & create dirty file
            target.write_text("VALUE = 999\n", encoding="utf-8")
            dirty = root / "temp_dirty.py"
            dirty.write_text("DIRTY = True\n", encoding="utf-8")

            rollback_ms = mgr.rollback(snap)
            self.assertEqual(target.read_text(encoding="utf-8"), "VALUE = 1\n")
            self.assertFalse(dirty.exists())
            self.assertLess(rollback_ms, 500.0)
            mgr.cleanup(snap)

    def test_reflex_coach_triggers_on_loop_stagnation_oscillation_and_stint_cap(self) -> None:
        # 1. Tool loop
        coach = ReflexCoach()
        d1 = coach.evaluate_turn("edit", "a.py", "First distinct reasoning step alpha.")
        self.assertEqual(d1.decision, "RETAIN_PLAYER")
        # Repeat exact same tool+target+args and stagnant thought to drop S_health < 0.50
        d2 = coach.evaluate_turn("edit", "a.py", "First distinct reasoning step alpha.")
        self.assertEqual(d2.decision, "DISPATCH_BENCH")
        self.assertIsNotNone(d2.swap_event)
        self.assertEqual(d2.swap_event.new_player, "Coder-Beta")
        self.assertEqual(d2.swap_event.new_fencing_token, 4903)

        # 2. Bigram Jaccard stagnation check
        self.assertGreaterEqual(
            bigram_jaccard("inspecting core module boundaries", "inspecting core module boundaries"),
            0.85,
        )

        # 3. Stint cap (15 steps)
        coach2 = ReflexCoach()
        for i in range(14):
            dec = coach2.evaluate_turn(f"tool_{i}", f"f_{i}.py", f"Unique thought step number {i} for {i*i}.")
            self.assertEqual(dec.decision, "RETAIN_PLAYER")
        dec15 = coach2.evaluate_turn("tool_14", "f_14.py", "Unique thought step fourteen final.")
        self.assertEqual(dec15.decision, "DISPATCH_BENCH")
        self.assertEqual(dec15.stint.stint_steps, 0)

    def test_mathematical_reflex_formula_single_axis_trips_and_ruzicka_jaccard(self) -> None:
        # Verify Ruzicka multiset symmetry, identity, and multiplicity sensitivity
        self.assertEqual(bigram_jaccard("alpha beta gamma", "alpha beta gamma"), 1.0)
        j_ab = bigram_jaccard("alpha beta gamma", "alpha beta delta")
        j_ba = bigram_jaccard("alpha beta delta", "alpha beta gamma")
        self.assertEqual(j_ab, j_ba)
        self.assertLess(bigram_jaccard("a b a b a b", "a b"), 0.5)

        # Single-axis 1: Pure retry storm (S_rep=0.0 over 3 turns, completely disjoint thoughts so S_stag=1.0)
        c_rep = ReflexCoach()
        disjoint_thoughts = [
            "Alpha bravo charlie delta echo foxtrot.",
            "Golf hotel india juliet kilo lima.",
            "Mike november oscar papa quebec romeo.",
        ]
        for i in range(2):
            d = c_rep.evaluate_turn("edit", "same.py", disjoint_thoughts[i], "same")
            self.assertAlmostEqual(
                d.metrics.s_health,
                round(0.40 * d.metrics.s_rep + 0.35 * d.metrics.s_stag + 0.25 * d.metrics.s_cycle, 4),
                places=4,
            )
            self.assertEqual(d.decision, "RETAIN_PLAYER")
        d3 = c_rep.evaluate_turn("edit", "same.py", disjoint_thoughts[2], "same")
        self.assertEqual(d3.decision, "DISPATCH_BENCH")
        self.assertIn("RETRY_STORM", d3.swap_event.reason)

        # Single-axis 2: Sustained thought stagnation (distinct tools, identical thoughts)
        c_stag = ReflexCoach()
        same_thought = "Checking invariant boundaries in the core domain layer."
        c_stag.evaluate_turn("tool_0", "f0.py", same_thought, "0")
        c_stag.evaluate_turn("tool_1", "f1.py", same_thought, "1")
        d_stag = c_stag.evaluate_turn("tool_2", "f2.py", same_thought, "2")
        self.assertEqual(d_stag.decision, "DISPATCH_BENCH")
        self.assertIn("STAGNATION_LOCK", d_stag.swap_event.reason)

        # Single-axis 3: Period-2 oscillation A -> B -> A -> B (distinct tools & thoughts)
        c_cyc = ReflexCoach()
        for idx, tgt in enumerate(["mod_a.py", "mod_b.py", "mod_a.py", "mod_b.py"]):
            d_cyc = c_cyc.evaluate_turn(f"tool_{idx}", tgt, f"Distinct reasoning iteration {idx} token {idx*7}.")
        self.assertEqual(d_cyc.decision, "DISPATCH_BENCH")
        self.assertIn("OSCILLATION_CYCLE", d_cyc.swap_event.reason)


class TestCouncilAgentPipelineAndServer(unittest.TestCase):
    def test_full_pipeline_generates_protocol_passes_gates_and_writes_html(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "core").mkdir()
            (root / "core" / "__init__.py").write_text("", encoding="utf-8")
            (root / "core" / "worker.py").write_text(
                "def run() -> int:\n    return 1\n",
                encoding="utf-8",
            )
            html_out = root / "audit.html"
            ledger_out = root / "MODEL_EVOLUTION.md"

            res = run_flowmind_pipeline(
                root,
                repo_owner="TestMaintainer",
                dry_run=False,
                learn=True,
                report_html=html_out,
                evolution_ledger_path=ledger_out,
                run_tests=False,
            )
            # Phase 3 created core/interfaces.py with ExecutionProtocol and passed all gates
            self.assertTrue(res.execution.all_gates_passed)
            self.assertFalse(res.execution.rollback_performed)
            self.assertTrue((root / "core" / "interfaces.py").exists())
            self.assertIn("ExecutionProtocol", (root / "core" / "interfaces.py").read_text(encoding="utf-8"))
            self.assertEqual(res.verdict.consensus_type, "UNANIMOUS")
            self.assertEqual(len(res.verdict.round_1_theses), 4)
            for row in res.verdict.round_3_matrix:
                expected_w = round(
                    0.30 * row.blast_radius_safety
                    + 0.25 * row.decoupling_gain
                    + 0.30 * row.invariant_enforcement
                    + 0.15 * row.delivery_velocity,
                    2,
                )
                self.assertAlmostEqual(row.weighted_score, expected_w, places=2)
            self.assertTrue(html_out.exists())
            self.assertIn("mermaid", html_out.read_text(encoding="utf-8"))
            self.assertIn("TestMaintainer", ledger_out.read_text(encoding="utf-8"))

            brain = CognitiveBrain(root / ".flowmind" / "brain.json")
            self.assertTrue(any(c.name == "TestMaintainer" for c in brain.state.credits))
            self.assertIn("TestMaintainer", brain.build_lineage_prompt("Refactor check"))

    def test_agent_rolls_back_when_layer_violation_fails_gate(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "core").mkdir()
            (root / "core" / "__init__.py").write_text("", encoding="utf-8")
            (root / "core" / "leaky.py").write_text(
                "import sqlite3\n\ndef query() -> None:\n    pass\n",
                encoding="utf-8",
            )
            res = run_flowmind_pipeline(
                root,
                repo_owner="LeakyOwner",
                dry_run=False,
                learn=False,
                run_tests=False,
            )
            self.assertFalse(res.execution.all_gates_passed)
            self.assertTrue(res.execution.rollback_performed)
            self.assertFalse((root / "core" / "interfaces.py").exists())

    def test_dev_tools_explain_debug_guide(self) -> None:
        ws = Path(__file__).resolve().parent.parent
        exp = explain_module(ws / "flowmind" / "coach.py", repo_path=ws)
        self.assertEqual(exp["module"], "flowmind.coach")
        self.assertTrue(any(c["name"] == "ReflexCoach" for c in exp["classes"]))

        dbg = debug_error("AttributeError: 'NoneType' object has no attribute 'execute'", repo_path=ws)
        self.assertTrue(len(dbg["root_causes"]) >= 1)

        gd = guide_change("Add Redis cache adapter", repo_path=ws)
        self.assertTrue(any("ExecutionProtocol" in s or "Protocol" in s for s in gd["recommended_steps"]))

    def test_self_audit_and_worker_eslint_check(self) -> None:
        ws = Path(__file__).resolve().parent.parent
        res = run_flowmind_pipeline(ws, repo_owner="Cosmic Souls", dry_run=True, learn=False, run_tests=False)
        for gate in res.execution.gates:
            if gate.status != "SKIPPED":
                self.assertEqual(gate.status, "PASSED", f"Gate {gate.gate_id} failed: {gate.details}")

    def test_http_cockpit_server_endpoints(self) -> None:
        ws = Path(__file__).resolve().parent.parent
        srv = serve_cockpit(host="127.0.0.1", port=0, workspace=ws)
        port = srv.server_address[1]
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/health", timeout=3) as r:
                health = json.loads(r.read().decode("utf-8"))
                self.assertEqual(health["status"], "ok")
                self.assertEqual(r.headers.get("X-Content-Type-Options"), "nosniff")
                self.assertEqual(r.headers.get("X-XSS-Protection"), "0")
                self.assertIn("00-", r.headers.get("traceparent", ""))

            # Verify RFC 9457 application/problem+json on 404
            with self.assertRaises(urllib.error.HTTPError) as err_ctx:
                urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/nonexistent", timeout=3)
            err = err_ctx.exception
            try:
                self.assertEqual(err.code, 404)
                self.assertIn("application/problem+json", err.headers.get("Content-Type", ""))
                prob = json.loads(err.read().decode("utf-8"))
                self.assertEqual(prob["status"], 404)
                self.assertIn("trace_id", prob)
            finally:
                err.close()

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/prr", timeout=5) as r:
                prr = json.loads(r.read().decode("utf-8"))
                self.assertEqual(prr["overall_status"], "PASS")
                self.assertEqual(prr["layers_passed"], 9)

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/brain", timeout=3) as r:
                brain = json.loads(r.read().decode("utf-8"))
                self.assertEqual(brain["stage_label"], "GEN_4_ACCREDITED")

            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/v1/telemetry/fault",
                data=json.dumps({"fault_type": "loop"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=3) as r:
                fault_resp = json.loads(r.read().decode("utf-8"))
                self.assertEqual(fault_resp["decision"], "DISPATCH_BENCH")
        finally:
            srv.shutdown()
            srv.server_close()


class TestEndToEndBlueprintCompliance(unittest.TestCase):
    def test_resilience_math_slo_burn_circuit_breaker_and_xfetch(self) -> None:
        # Full jitter backoff bounded in [0, min(cap, base * 2^attempt)]
        rng = random.Random(42)
        for attempt in range(6):
            delay = full_jitter_backoff(attempt, base_seconds=0.1, cap_seconds=2.0, rng=rng)
            self.assertGreaterEqual(delay, 0.0)
            self.assertLessEqual(delay, min(2.0, 0.1 * (2 ** attempt)))

        # XFetch probabilistic early expiration: as u -> 0+, -ln(u) grows -> triggers refresh
        self.assertTrue(xfetch_should_refresh(ttl_remaining=1.0, compute_delta=1.0, beta=1.0, u=0.01))
        self.assertFalse(xfetch_should_refresh(ttl_remaining=10.0, compute_delta=0.5, beta=1.0, u=0.99))

        # Circuit breaker Closed -> Open -> Half-Open -> Closed
        cb = CircuitBreaker(failure_threshold=2, recovery_timeout_seconds=5.0, permitted_half_open_calls=1)
        for _ in range(2):
            with self.assertRaises(RuntimeError):
                cb.call(lambda: (_ for _ in ()).throw(RuntimeError("boom")), now=10.0)
        self.assertEqual(cb.state, "OPEN")
        with self.assertRaises(CircuitBreakerOpenError):
            cb.call(lambda: "ok", now=12.0)
        self.assertEqual(cb.call(lambda: "recovered", now=16.0), "recovered")
        self.assertEqual(cb.state, "CLOSED")

        # Google SRE 99.9% SLO multi-window multi-burn-rate math
        # 14.4 * 0.001 = 0.0144 error rate threshold for fast burn (2% of 30d budget in 1h)
        evals = evaluate_slo_burn(0.999, long_window_error_rate=0.015, short_window_error_rate=0.02)
        self.assertTrue(evals[0].firing)
        self.assertEqual(evals[0].notification, "PAGE")
        evals_safe = evaluate_slo_burn(0.999, long_window_error_rate=0.0005, short_window_error_rate=0.02)
        self.assertFalse(evals_safe[0].firing)

        # W3C traceparent preservation of trace_id across hops
        incoming = "00-4bf92f3577b34da6a3ce929d0e0e4736-00f067aa0ba902b7-01"
        tp_out, trace_id, span_id = parse_or_mint_traceparent(incoming)
        self.assertEqual(trace_id, "4bf92f3577b34da6a3ce929d0e0e4736")
        self.assertNotEqual(span_id, "00f067aa0ba902b7")
        self.assertTrue(tp_out.startswith(f"00-{trace_id}-"))

    def test_prr_9_layer_audit_and_cyclonedx_sbom_and_secret_scan(self) -> None:
        ws = Path(__file__).resolve().parent.parent
        prr = run_prr_audit(ws, risk_tier="L2")
        self.assertEqual(prr.overall_status, "PASS", f"PRR gaps: {[(l.layer_number, l.gaps) for l in prr.layers if l.gaps]}")
        self.assertEqual(prr.layers_passed, 9)

        sbom = generate_cyclonedx_sbom(ws)
        self.assertEqual(sbom["bomFormat"], "CycloneDX")
        self.assertEqual(sbom["specVersion"], "1.6")
        names = {c["name"] for c in sbom["components"]}
        self.assertIn("pydantic", names)
        self.assertIn("eslint", names)

        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "leak.py"
            fake_key = "AKIA" + "1234567890ABCDEF"
            bad.write_text(f'KEY = "{fake_key}"\n', encoding="utf-8")
            hits = scan_secrets(tmp)
            self.assertEqual(len(hits), 1)
            self.assertEqual(hits[0]["rule"], "aws-access-key")

    def test_pre_commit_hook_blocks_env_and_hardcoded_secrets(self) -> None:
        hook_path = Path(__file__).resolve().parent.parent / ".githooks" / "pre-commit"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            subprocess.run(["git", "init"], cwd=tmp, check=True, capture_output=True)
            # Test 1: .env filename blocked even if force-staged
            (root / ".env").write_text("DEBUG=true\n", encoding="utf-8")
            subprocess.run(["git", "add", "-f", ".env"], cwd=tmp, check=True, capture_output=True)
            res_env = subprocess.run([str(hook_path)], cwd=tmp, capture_output=True, text=True)
            self.assertNotEqual(res_env.returncode, 0)
            self.assertIn("Blocked sensitive filename", res_env.stderr)

            # Test 2: clean file passes
            subprocess.run(["git", "reset", ".env"], cwd=tmp, check=True, capture_output=True)
            (root / "clean.py").write_text("X = 1\n", encoding="utf-8")
            subprocess.run(["git", "add", "clean.py"], cwd=tmp, check=True, capture_output=True)
            res_clean = subprocess.run([str(hook_path)], cwd=tmp, capture_output=True, text=True)
            self.assertEqual(res_clean.returncode, 0)

            # Test 3: hardcoded token in staged python file blocked
            fake_pat = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2"
            (root / "secret.py").write_text(f'TOKEN = "{fake_pat}"\n', encoding="utf-8")
            subprocess.run(["git", "add", "secret.py"], cwd=tmp, check=True, capture_output=True)
            res_secret = subprocess.run([str(hook_path)], cwd=tmp, capture_output=True, text=True)
            self.assertNotEqual(res_secret.returncode, 0)
            self.assertIn("github-pat", res_secret.stderr)


if __name__ == "__main__":
    unittest.main()
