"""Strictly typed Pydantic schemas for FlowMind archaeology, council, directives, and telemetry."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------------------------------------------------------------------
# Gen 0: Repository Archaeology Schemas
# ---------------------------------------------------------------------------


class IntentTagHit(BaseModel):
    tag: Literal["HACK", "WORKAROUND", "BUG_FIX", "REFACTOR", "TODO", "FIXME"]
    file_path: str
    line: int
    source: Literal["comment", "commit"]
    excerpt: str


class ChurnHotspot(BaseModel):
    file_path: str
    commit_count: int
    unique_authors: int
    author_entropy: float = Field(ge=0.0, description="Conway Shannon entropy H in bits")
    pielou_evenness: float = Field(
        default=1.0, ge=0.0, le=1.0, description="Normalized Shannon evenness J = H / log2(N)"
    )
    firefighting_bursts: int = Field(
        default=0, description="Consecutive commit pairs within <=72h on this file"
    )
    firefighting_intensity: float = Field(
        default=0.0, ge=0.0, description="Exponential time-decay burst intensity sum(exp(-lambda * dt_h))"
    )


class ModuleMetrics(BaseModel):
    module_name: str
    file_path: str
    loc: int
    classes: list[str] = Field(default_factory=list)
    functions: list[str] = Field(default_factory=list)
    imports: list[str] = Field(default_factory=list)
    internal_calls: list[str] = Field(default_factory=list)
    fan_in: int = 0
    fan_out: int = 0
    instability: float = Field(
        default=0.0, ge=0.0, le=1.0, description="Robert Martin Instability I = Ce / (Ca + Ce)"
    )
    betweenness_centrality: float = Field(
        default=0.0, ge=0.0, description="Brandes shortest-path betweenness centrality"
    )
    pagerank: float = Field(
        default=0.0, ge=0.0, description="Power-iteration structural PageRank score"
    )
    max_cyclomatic_complexity: int = Field(default=1, ge=1)
    layer: Literal["core", "services", "adapters", "api", "tests", "unknown"] = "unknown"
    is_god_class_candidate: bool = False
    god_class_reasons: list[str] = Field(default_factory=list)


class LayerViolation(BaseModel):
    source_module: str
    target_module: str
    source_layer: str
    target_layer: str
    reason: str


class ArchaeologyReport(BaseModel):
    model_config = ConfigDict(extra="forbid")

    repo_name: str
    repo_path: str
    repo_owner: str = "Unknown"
    scanned_at: str = Field(default_factory=utc_now_iso)
    modules_scanned: int = 0
    call_boundaries: int = 0
    import_edges: list[tuple[str, str]] = Field(default_factory=list)
    call_edges: list[tuple[str, str]] = Field(default_factory=list)
    dependency_cycles: list[list[str]] = Field(default_factory=list)
    modules: list[ModuleMetrics] = Field(default_factory=list)
    layer_violations: list[LayerViolation] = Field(default_factory=list)
    commits_mined: int = 0
    repo_author_entropy: float = 0.0
    churn_hotspots: list[ChurnHotspot] = Field(default_factory=list)
    intent_tags: list[IntentTagHit] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Gen 1: Deliberation Council Schemas (4 Personas, 3 Rounds)
# ---------------------------------------------------------------------------


class PersonaProfile(BaseModel):
    name: str
    role: str
    focus: str
    quote: str
    traits: dict[str, int]


class PersonaThesis(BaseModel):
    persona: str
    role: str
    thesis_title: str
    findings: list[str]
    recommended_strategy: str
    confidence: float = Field(ge=0.0, le=1.0)


class CrossCritique(BaseModel):
    critic: str
    target_persona: str
    critique: str
    ruled_out_approach: str | None = None


class TradeOffRow(BaseModel):
    strategy_name: str
    blast_radius_safety: int = Field(ge=0, le=100)
    decoupling_gain: int = Field(ge=0, le=100)
    invariant_enforcement: int = Field(ge=0, le=100)
    delivery_velocity: int = Field(ge=0, le=100)
    weighted_score: float = Field(ge=0.0, le=100.0)


class CouncilVerdict(BaseModel):
    model_config = ConfigDict(extra="forbid")

    winning_strategy: str
    consensus_type: Literal["UNANIMOUS", "MAJORITY"]
    round_1_theses: list[PersonaThesis]
    round_2_critiques: list[CrossCritique]
    round_3_matrix: list[TradeOffRow]
    ruled_out_dead_ends: list[str]
    developer_mental_model: str
    engineering_lessons: list[str]


# ---------------------------------------------------------------------------
# Gen 2: Machine-Readable Directives & Verification Gates
# ---------------------------------------------------------------------------


class ArchitecturalInvariant(BaseModel):
    id: str
    rule: str
    invariant_type: str
    enforcement_scope: str
    verification_heuristic: str
    accredited_lineage: str


class ExecutionDirective(BaseModel):
    step_number: int = Field(ge=1)
    action_type: Literal["CREATE_FILE", "MODIFY_FILE", "EXTRACT_PROTOCOL", "AUDIT_ONLY"]
    target_file: str
    target_symbol: str
    instruction: str
    preconditions: list[str] = Field(default_factory=list)
    postconditions: list[str] = Field(default_factory=list)
    diff_strategy: str = "IN_PLACE_GUARDED"


class VerificationGate(BaseModel):
    gate_id: str
    gate_name: str
    gate_type: Literal[
        "AST_SYNTAX_CHECK",
        "IMPORT_INVARIANT_CHECK",
        "CYCLE_CHECK",
        "PYTHON_PRODUCTION_CHECK",
        "ESLINT_JS_TS_CHECK",
        "COMPLEXITY_BUDGET_CHECK",
        "TEST_SUITE_CHECK",
    ]
    target: str
    criteria: str
    status: Literal["PENDING", "PASSED", "FAILED", "SKIPPED"] = "PENDING"
    details: str = ""


class TaskDirectiveSpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: str
    title: str
    architectural_invariants: list[ArchitecturalInvariant]
    execution_directives: list[ExecutionDirective]
    verification_gates: list[VerificationGate]


class AgentExecutionReport(BaseModel):
    task_id: str
    dry_run: bool
    phases_completed: list[str]
    mutated_files: list[str]
    gates: list[VerificationGate]
    all_gates_passed: bool
    rollback_performed: bool = False
    rollback_ms: float | None = None
    coach_decisions: list[ReflexDecision] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Gen 3: Deterministic Reflex Coach, CAS Fencing, RFC 6902 State Bus & Bench Rotation
# ---------------------------------------------------------------------------


class RFC6902Op(BaseModel):
    op: Literal["add", "remove", "replace", "move", "copy", "test"]
    path: str
    value: Any = None
    from_path: str | None = Field(default=None, alias="from")

    model_config = ConfigDict(populate_by_name=True)


class StintState(BaseModel):
    stint_id: int = 1
    tier: Literal[1, 2, 3] = 2
    active_player: str = "Coder-Alpha"
    fencing_token: int = 4902
    stint_steps: int = 0
    total_steps: int = 0
    stint_tokens: int = 0
    kv_cache_ttl_seconds: int = 3600


class CoachMetrics(BaseModel):
    s_rep: float = Field(ge=0.0, le=1.0)
    s_stag: float = Field(ge=0.0, le=1.0)
    s_cycle: float = Field(ge=0.0, le=1.0)
    s_health: float = Field(ge=0.0, le=1.0)
    hash_collisions: int = 0
    bigram_similarity: float = 0.0
    cycle_detected: bool = False
    latency_us: float = 0.0


class BenchSwapEvent(BaseModel):
    old_player: str
    new_player: str
    old_fencing_token: int
    new_fencing_token: int
    old_tier: int
    new_tier: int
    reason: str
    rollback_ms: float
    patch_ops: list[RFC6902Op]
    timestamp: str = Field(default_factory=utc_now_iso)


class ReflexDecision(BaseModel):
    step: int
    decision: Literal["RETAIN_PLAYER", "DISPATCH_BENCH"]
    metrics: CoachMetrics
    stint: StintState
    swap_event: BenchSwapEvent | None = None
    log_lines: list[str] = Field(default_factory=list)


# ---------------------------------------------------------------------------
# Gen 4+: Cognitive Brain, Attribution Lineage & Retrospectives
# ---------------------------------------------------------------------------


class CreditEntry(BaseModel):
    name: str
    author: str
    capability: str
    command_or_pattern: str
    tags: list[str] = Field(default_factory=list)


class EvolutionStage(BaseModel):
    stage: int
    generation: str
    title: str
    repo: str
    summary: str
    invariants_codified: list[str] = Field(default_factory=list)
    accredited_authors: list[str] = Field(default_factory=list)
    timestamp: str = Field(default_factory=utc_now_iso)


class RetrospectiveReport(BaseModel):
    repo: str
    stage: str
    credit_owner: str
    license: str = "MIT"
    summary: str
    intent: str
    invariants: list[str]
    ruled_out: list[str]
    takeaways: list[str]
    milestones: list[str]


class CognitiveBrainState(BaseModel):
    stage_label: str = "GEN_4_ACCREDITED"
    current_stage: int = 180
    carriers: list[str] = Field(
        default_factory=lambda: ["gemma", "claude", "gpt", "gemini"]
    )
    invariants_verified_count: int = 93
    fencing_token: int = 4902
    credits: list[CreditEntry] = Field(default_factory=list)
    stages: list[EvolutionStage] = Field(default_factory=list)
    retrospectives: dict[str, RetrospectiveReport] = Field(default_factory=dict)
