"""Unified FlowMind pipeline orchestrator across Gen 0 through Gen 4+."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from flowmind.agent import CodingAgent
from flowmind.archaeology import analyze_repository
from flowmind.brain import CognitiveBrain
from flowmind.coach import ReflexCoach
from flowmind.council import DeliberationCouncil
from flowmind.directives import compile_directives
from flowmind.graph import DiGraph
from flowmind.providers import ModelCarrier, ProviderName
from flowmind.report import write_html_audit_report
from flowmind.schemas import (
    AgentExecutionReport,
    ArchaeologyReport,
    CouncilVerdict,
    EvolutionStage,
    RetrospectiveReport,
    TaskDirectiveSpec,
)
from flowmind.tools import discover_repo_owner, synthesize_retrospective


@dataclass
class FlowMindPipelineResult:
    archaeology: ArchaeologyReport
    graph: DiGraph
    verdict: CouncilVerdict
    spec: TaskDirectiveSpec
    execution: AgentExecutionReport
    retrospective: RetrospectiveReport
    stage: EvolutionStage
    html_report_path: Path | None = None


def append_model_evolution_entry(
    ledger_path: Path,
    stage: EvolutionStage,
    retro: RetrospectiveReport,
    spec: TaskDirectiveSpec,
) -> None:
    """Append an accredited stage entry to MODEL_EVOLUTION.md."""
    header = (
        "# MODEL_EVOLUTION.md — FlowMind Cognitive Lineage & Owner Accreditation Ledger\n\n"
        "Every scanned repository teaches FlowMind's Cognitive Brain new invariants and credits the original owners/maintainers.\n\n"
    )
    if not ledger_path.exists():
        ledger_path.write_text(header, encoding="utf-8")

    entry = (
        f"## Stage {stage.stage} — `{retro.repo}`\n"
        f"- **Timestamp:** {stage.timestamp}\n"
        f"- **Accredited Owner:** {retro.credit_owner}\n"
        f"- **Directive Spec:** `{spec.task_id}`\n"
        f"- **Summary:** {retro.summary}\n"
        f"- **Invariants Codified:**\n"
        + "".join(f"  - `{inv}`\n" for inv in retro.invariants)
        + f"- **Ruled-Out Dead Ends:**\n"
        + "".join(f"  - {de}\n" for de in retro.ruled_out)
        + "\n"
    )
    with ledger_path.open("a", encoding="utf-8") as fh:
        fh.write(entry)


def run_flowmind_pipeline(
    repo_path: str | Path,
    repo_owner: str | None = None,
    model_provider: ProviderName = "auto",
    dry_run: bool = True,
    learn: bool = True,
    report_html: str | Path | None = None,
    brain_path: str | Path | None = None,
    evolution_ledger_path: str | Path | None = None,
    run_tests: bool = True,
) -> FlowMindPipelineResult:
    root = Path(repo_path).resolve()
    owner = discover_repo_owner(root, explicit_owner=repo_owner)
    brain = CognitiveBrain(brain_path or (root / ".flowmind" / "brain.json"))
    carrier = ModelCarrier(provider=model_provider)

    # Gen 0: Archaeology
    archaeology, graph = analyze_repository(root, repo_owner=owner)

    # Gen 1: Deliberation Council
    council = DeliberationCouncil(brain=brain, carrier=carrier)
    verdict = council.deliberate(archaeology, graph)

    # Gen 2: Directive Spec & Guarded Coding Agent (with Gen 3 Coach)
    next_stage_num = brain.state.current_stage + 1
    spec = compile_directives(archaeology, verdict, sequence_num=next_stage_num)
    coach = ReflexCoach(initial_fencing_token=brain.state.fencing_token)
    agent = CodingAgent(root, brain=brain, coach=coach)
    execution = agent.execute(spec, archaeology, dry_run=dry_run, run_tests=run_tests)
    brain.advance_fencing_token(coach.stint.fencing_token)

    # Gen 4+: Cognitive Brain Learning & Owner Accreditation
    retro = synthesize_retrospective(
        archaeology, verdict, stage_num=next_stage_num, owner=owner
    )
    if learn:
        stage = brain.record_stage(
            repo=archaeology.repo_name,
            title=verdict.winning_strategy,
            summary=retro.summary,
            invariants=[inv.rule for inv in spec.architectural_invariants],
            owner=owner,
            retrospective=retro,
        )
        if evolution_ledger_path is not None:
            append_model_evolution_entry(Path(evolution_ledger_path), stage, retro, spec)
    else:
        stage = brain.state.stages[-1]

    written_html: Path | None = None
    if report_html is not None:
        written_html = write_html_audit_report(
            report_html,
            report=archaeology,
            verdict=verdict,
            spec=spec,
            exec_report=execution,
            retro=retro,
            graph=graph,
        )

    return FlowMindPipelineResult(
        archaeology=archaeology,
        graph=graph,
        verdict=verdict,
        spec=spec,
        execution=execution,
        retrospective=retro,
        stage=stage,
        html_report_path=written_html,
    )
