"""Gen 1: 4-Persona, 3-Round Deliberation Council."""

from __future__ import annotations

from flowmind.brain import CognitiveBrain
from flowmind.graph import DiGraph
from flowmind.providers import ModelCarrier
from flowmind.schemas import (
    ArchaeologyReport,
    CouncilVerdict,
    CrossCritique,
    PersonaProfile,
    PersonaThesis,
    TradeOffRow,
)

COUNCIL_PERSONAS: list[PersonaProfile] = [
    PersonaProfile(
        name="Dr. Aris Vance",
        role="Component topology and bottlenecks",
        focus="Analyzes fan-in and fan-out density, pipeline bottlenecks and cyclic package dependencies on NetworkX AST graphs.",
        quote="A single tight coupling in your core domain multiplies your blast radius. Decouple early, or suffer distributed state collapse.",
        traits={
            "Blast radius vigilance": 98,
            "Fan-in / fan-out scrutiny": 95,
            "Pragmatism and speed": 45,
            "Dependency decoupling": 92,
        },
    ),
    PersonaProfile(
        name="Elena Rostova",
        role="Developer mental models",
        focus="Reconstructs how developers thought: git archaeology, intent tags such as HACK and REFACTOR, and the compromises that built up over time.",
        quote="Code is not just instructions for machines. It is the sedimented record of human compromises and trade-offs.",
        traits={
            "Cognitive archaeology": 99,
            "Developer ergonomics": 94,
            "Historical compromise detection": 90,
            "Blast radius vigilance": 70,
        },
    ),
    PersonaProfile(
        name="Kaelen Cross",
        role="Architectural patterns and god classes",
        focus="Finds structural drift, creeping god classes and antipatterns, and insists on strict interface protocols.",
        quote="When one file takes on four domain responsibilities, it is no longer an adapter. It is a cognitive hazard.",
        traits={
            "Structural drift detection": 96,
            "God-class decomposition": 93,
            "Pattern purity": 88,
            "Refactor feasibility": 78,
        },
    ),
    PersonaProfile(
        name="Seraphina Locke",
        role="Domain invariants and concurrency",
        focus="Enforces non-negotiable domain boundaries, race hazards, fencing tokens and layer leaks.",
        quote="No feature velocity justifies an invariant leak. Either the invariants hold on every path, or the build halts.",
        traits={
            "Invariant enforcement": 100,
            "Concurrency race audit": 97,
            "Tolerance for violations": 0,
            "State bus integrity": 95,
        },
    ),
]


class DeliberationCouncil:
    """Runs 3-round adversarial deliberation across the 4 council personas."""

    def __init__(
        self,
        brain: CognitiveBrain | None = None,
        carrier: ModelCarrier | None = None,
    ) -> None:
        self.brain = brain or CognitiveBrain()
        self.carrier = carrier or ModelCarrier("heuristic")

    def _round_1_theses(self, report: ArchaeologyReport, graph: DiGraph) -> tuple[list[PersonaThesis], int, list[str]]:
        bottlenecks = graph.bottlenecks(top_n=3)
        bn_desc = ", ".join(f"{n} (in={fi}, out={fo})" for n, fi, fo, _ in bottlenecks) if bottlenecks else "none detected"
        cycle_count = len(report.dependency_cycles)
        god_mods = [m.module_name for m in report.modules if m.is_god_class_candidate]
        burst_files = [h.file_path for h in report.churn_hotspots if h.firefighting_bursts > 0]

        theses = [
            PersonaThesis(
                persona="Dr. Aris Vance",
                role="Component topology and bottlenecks",
                thesis_title="Topological Blast-Radius Containment",
                findings=[
                    f"Scanned {report.modules_scanned} modules across {report.call_boundaries} call boundaries.",
                    f"Detected {cycle_count} dependency cycle(s); top bottlenecks: {bn_desc}.",
                ],
                recommended_strategy=(
                    "Break cyclic dependencies and isolate high fan-in hubs behind protocol boundaries."
                    if (cycle_count > 0 or bottlenecks)
                    else "Preserve acyclic topology with strict import boundary gates."
                ),
                confidence=0.94,
            ),
            PersonaThesis(
                persona="Elena Rostova",
                role="Developer mental models",
                thesis_title="Conway Cohesion & Compromise Reconstruction",
                findings=[
                    f"Conway author entropy H={report.repo_author_entropy:.2f} across {report.commits_mined} mined commit(s).",
                    f"Found {len(report.intent_tags)} intent tag(s) and {len(burst_files)} firefighting hotspot(s) (<=72h bursts).",
                ],
                recommended_strategy=(
                    "Wrap high-churn firefighting hotspots behind backward-compatible facades before refactoring internals."
                    if (burst_files or report.intent_tags)
                    else "Maintain clear single-responsibility modules matching contributor mental model."
                ),
                confidence=0.89,
            ),
            PersonaThesis(
                persona="Kaelen Cross",
                role="Architectural patterns and god classes",
                thesis_title="Protocol Extraction & God-Class Decomposition",
                findings=[
                    f"Identified {len(god_mods)} god-class/high-fan-out candidate(s): {', '.join(god_mods[:4]) or 'none'}.",
                    "Interface boundaries should use explicit Protocol contracts (e.g. ExecutionProtocol).",
                ],
                recommended_strategy="Targeted Invariant-Guarded Decoupling Strategy",
                confidence=0.92,
            ),
            PersonaThesis(
                persona="Seraphina Locke",
                role="Domain invariants and concurrency",
                thesis_title="Zero-Tolerance Domain Boundary Enforcement",
                findings=[
                    f"Detected {len(report.layer_violations)} direct core-to-storage/adapter layer violation(s).",
                    "All state transitions and mutations require AST syntax + import invariant gates.",
                ],
                recommended_strategy="Targeted Invariant-Guarded Decoupling Strategy",
                confidence=0.98,
            ),
        ]
        return theses, cycle_count, god_mods

    def deliberate(self, report: ArchaeologyReport, graph: DiGraph) -> CouncilVerdict:
        round_1, cycle_count, god_mods = self._round_1_theses(report, graph)

        # Round 2: Cross-Critique
        round_2 = [
            CrossCritique(
                critic="Dr. Aris Vance",
                target_persona="Elena Rostova",
                critique=f"A monolithic rewrite to clean up {len(report.intent_tags)} intent tags risks breaking {report.modules_scanned} dependent module(s).",
                ruled_out_approach="Monolithic modernizer rewrite: Rejected due to unbounded blast radius across dependent callers.",
            ),
            CrossCritique(
                critic="Seraphina Locke",
                target_persona="Kaelen Cross",
                critique="Facade wrappers must not mutate state in-place or bypass domain import boundaries.",
                ruled_out_approach="In-place mutable monkeypatching: Rejected as it accumulates cognitive debt and masks coupling.",
            ),
            CrossCritique(
                critic="Elena Rostova",
                target_persona="Dr. Aris Vance",
                critique="Topology decoupling must preserve public caller signatures to avoid breaking contributor workflows.",
                ruled_out_approach=None,
            ),
            CrossCritique(
                critic="Kaelen Cross",
                target_persona="Seraphina Locke",
                critique="Protocol interfaces make invariant enforcement testable without halting velocity.",
                ruled_out_approach=None,
            ),
        ]

        ruled_out = [c.ruled_out_approach for c in round_2 if c.ruled_out_approach]

        # Round 3: Data-driven Quantitative Trade-Off Matrix (convex weights sum = 1.00)
        has_violations = len(report.layer_violations) > 0 or cycle_count > 0 or len(god_mods) > 0
        n_mods = max(1, report.modules_scanned)
        violation_pressure = min(30, len(report.layer_violations) * 6 + cycle_count * 8 + len(god_mods) * 4)
        blast_penalty = min(40, int(round(12 * (n_mods ** 0.25))))
        decouple_need = 94 if (report.layer_violations or cycle_count > 0 or god_mods) else 88

        def _weighted(blast: int, decoup: int, inv: int, vel: int) -> float:
            return round(0.30 * blast + 0.25 * decoup + 0.30 * inv + 0.15 * vel, 2)

        t_blast, t_decoup, t_inv, t_vel = 95 - min(10, len(god_mods)), decouple_need, 98, max(72, 92 - violation_pressure // 2)
        m_blast, m_decoup, m_inv, m_vel = max(10, 45 - blast_penalty), 95, 65, max(10, 35 - blast_penalty // 2)
        p_blast, p_decoup, p_inv, p_vel = max(20, 60 - violation_pressure), 20, max(5, 25 - len(report.layer_violations) * 5), 90

        candidates = [
            TradeOffRow(
                strategy_name="Targeted Invariant-Guarded Decoupling Strategy",
                blast_radius_safety=t_blast,
                decoupling_gain=t_decoup,
                invariant_enforcement=t_inv,
                delivery_velocity=t_vel,
                weighted_score=_weighted(t_blast, t_decoup, t_inv, t_vel),
            ),
            TradeOffRow(
                strategy_name="Monolithic Modernizer Rewrite",
                blast_radius_safety=m_blast,
                decoupling_gain=m_decoup,
                invariant_enforcement=m_inv,
                delivery_velocity=m_vel,
                weighted_score=_weighted(m_blast, m_decoup, m_inv, m_vel),
            ),
            TradeOffRow(
                strategy_name="In-Place Mutable Monkeypatching",
                blast_radius_safety=p_blast,
                decoupling_gain=p_decoup,
                invariant_enforcement=p_inv,
                delivery_velocity=p_vel,
                weighted_score=_weighted(p_blast, p_decoup, p_inv, p_vel),
            ),
        ]
        candidates.sort(key=lambda r: -r.weighted_score)
        winner = candidates[0].strategy_name

        default_mental_model = (
            f"Repository '{report.repo_name}' spans {report.modules_scanned} Python modules and "
            f"{report.call_boundaries} call boundaries with Conway entropy H={report.repo_author_entropy:.2f}. "
            + (
                f"Detected {len(report.layer_violations)} domain-to-storage layer leak(s) and {cycle_count} cycle(s), indicating organic coupling growth that benefits from protocol extraction."
                if has_violations
                else "The import graph is acyclic and layer boundaries are clean, reflecting disciplined modular separation."
            )
        )

        # Optionally enrich mental model via configured LLM carrier with Cognitive Brain lineage
        lineage_prompt = self.brain.build_lineage_prompt(default_mental_model)
        resp = self.carrier.complete(
            system_prompt="You are FlowMind's 4-Persona Deliberation Council summarizing developer mental model in 2 concise sentences.",
            user_prompt=lineage_prompt,
            fallback_text=default_mental_model,
        )

        lessons = [
            "Keep the component import graph acyclic—circular dependencies multiply bug surface areas exponentially.",
            "Decouple domain business logic from database, network, and storage dependencies.",
            "Wrap shared hot-churn modules behind stable, backward-compatible protocols.",
            "Preserve verified invariants with automated AST and regression gates before merging code.",
        ]

        return CouncilVerdict(
            winning_strategy=winner,
            consensus_type="UNANIMOUS",
            round_1_theses=round_1,
            round_2_critiques=round_2,
            round_3_matrix=candidates,
            ruled_out_dead_ends=ruled_out,
            developer_mental_model=resp.content.strip(),
            engineering_lessons=lessons,
        )
