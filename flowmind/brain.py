"""Gen 4+: Cognitive Brain ledger, evolution stage tracking, and lineage prompt injection."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from flowmind.schemas import (
    CognitiveBrainState,
    CreditEntry,
    EvolutionStage,
    RetrospectiveReport,
)

DEFAULT_CREDITS: list[CreditEntry] = [
    CreditEntry(
        name="Cosmic Souls Of Sovereignty Inc.",
        author="@new-world-arkitech",
        capability="Genesis invariant reasoning engine, multi-agent dialectic consensus & GitHub Actions runner.",
        command_or_pattern="flowmind . --repo-owner 'Cosmic Souls'",
        tags=["sovereignty", "cognitive", "brain", "invariant"],
    ),
    CreditEntry(
        name="Martin Kleppmann",
        author="Author, Designing Data-Intensive Applications",
        capability="Monotonic fencing tokens that stop zombie agents from making split-brain changes.",
        command_or_pattern="fencing_token >= max_accepted_token",
        tags=["distributed", "consistency", "state", "bus"],
    ),
    CreditEntry(
        name="NetworkX project",
        author="Aric Hagberg, Dan Schult, Pieter Swart",
        capability="Directed AST call and dependency graphs, cycle detection, fan-in and fan-out metrics.",
        command_or_pattern="nx.DiGraph()",
        tags=["graph", "dag", "topology", "python"],
    ),
    CreditEntry(
        name="NATS.io and Derek Collison",
        author="Synadia and CNCF",
        capability="JetStream key-value buckets for asynchronous agent coordination.",
        command_or_pattern="NATS JetStream KV + revision CAS",
        tags=["synadia", "event", "broker"],
    ),
    CreditEntry(
        name="Salvatore Sanfilippo (antirez)",
        author="Creator of Redis",
        capability="Sub-millisecond atomic compare-and-swap for bench swaps and shared ledgers.",
        command_or_pattern="FLOWMIND_STATE_BUS_BACKEND=redis",
        tags=["redis", "memory", "cas"],
    ),
    CreditEntry(
        name="Firecracker team",
        author="Amazon Web Services open source",
        capability="Copy-on-write snapshots and roughly 28 ms rollback of failed stints over vsock.",
        command_or_pattern="sandbox_provider = firecracker_vsock",
        tags=["microvm", "aws", "sandbox", "isolation"],
    ),
    CreditEntry(
        name="Samuel Colvin and Pydantic",
        author="Pydantic and FastAPI ecosystem",
        capability="Strictly typed schemas for archaeology, verdicts and RFC 6902 directives.",
        command_or_pattern="BaseModel + strict gates",
        tags=["validation", "types", "schema"],
    ),
    CreditEntry(
        name="Google Gemma team",
        author="Google DeepMind",
        capability="Compact 3B open weights that run locally through Ollama, vLLM or SGLang.",
        command_or_pattern="flowmind --model-provider gemma",
        tags=["open", "model", "carrier", "local"],
    ),
    CreditEntry(
        name="Mermaid.js team",
        author="Knut Sveidqvist and community",
        capability="Interactive architecture diagrams inside HTML audit reports.",
        command_or_pattern="flowmind --report-html audit.html",
        tags=["diagrams", "visual", "dag"],
    ),
    CreditEntry(
        name="RFC 6902 authors",
        author="Paul Bryan and Mark Nottingham (IETF)",
        capability="Deterministic JSON Patch for atomic handoffs and timeout sync.",
        command_or_pattern='{"op":"replace","path":"/ast/state"}',
        tags=["json", "patch", "ietf", "standard"],
    ),
]


class CognitiveBrain:
    """Thread-safe, atomically persisted Cognitive Brain ledger with owner accreditation."""

    def __init__(self, storage_path: str | Path | None = None) -> None:
        self.storage_path = (
            Path(storage_path)
            if storage_path is not None
            else Path.cwd() / ".flowmind" / "brain.json"
        )
        self._lock = threading.Lock()
        self.load_warning: str | None = None
        self.state = self._load_or_init()

    def _load_or_init(self) -> CognitiveBrainState:
        if self.storage_path.exists():
            try:
                raw = json.loads(self.storage_path.read_text(encoding="utf-8"))
                return CognitiveBrainState.model_validate(raw)
            except Exception as exc:
                self.load_warning = f"Corrupt brain ledger at {self.storage_path} ({exc}); reinitialized baseline."
        return CognitiveBrainState(
            carriers=["gemma", "claude", "gpt", "gemini", "cloudflare"],
            credits=list(DEFAULT_CREDITS),
            stages=[
                EvolutionStage(
                    stage=180,
                    generation="GEN_4_ACCREDITED",
                    title="Cognitive Brain & Deterministic Reflex Coach Baseline",
                    repo="new-world-arkitech/RepoRewards",
                    summary="Baseline cognitive ledger with 93+ codified invariants and pluggable model carriers.",
                    invariants_codified=[
                        "INV-001: Domain entities must not directly import storage adapters.",
                        "INV-002: State transitions must enforce monotonic CAS fencing tokens.",
                    ],
                    accredited_authors=[c.name for c in DEFAULT_CREDITS],
                )
            ],
        )

    def save(self) -> None:
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = self.storage_path.with_suffix(".json.tmp")
        tmp_path.write_text(self.state.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp_path, self.storage_path)

    def record_stage(
        self,
        repo: str,
        title: str,
        summary: str,
        invariants: list[str],
        owner: str = "Unknown",
        retrospective: RetrospectiveReport | None = None,
    ) -> EvolutionStage:
        with self._lock:
            self.state.current_stage += 1
            known_invs = {inv for st in self.state.stages for inv in st.invariants_codified}
            new_invs = [inv for inv in invariants if inv not in known_invs]
            self.state.invariants_verified_count += len(new_invs)

            stage = EvolutionStage(
                stage=self.state.current_stage,
                generation=self.state.stage_label,
                title=title,
                repo=repo,
                summary=summary,
                invariants_codified=invariants,
                accredited_authors=[owner] + [c.name for c in self.state.credits[:5]],
            )
            self.state.stages.append(stage)
            if owner and owner != "Unknown" and not any(
                c.name.lower() == owner.lower() for c in self.state.credits
            ):
                self.state.credits.append(
                    CreditEntry(
                        name=owner,
                        author=f"Maintainer of {repo}",
                        capability=f"Accredited invariants and architecture patterns from {repo}.",
                        command_or_pattern=f"flowmind {repo} --repo-owner '{owner}'",
                        tags=["accredited", "maintainer", repo.lower()],
                    )
                )
            if retrospective is not None:
                self.state.retrospectives[repo] = retrospective
            self.save()
            return stage

    def advance_fencing_token(self, new_token: int) -> None:
        with self._lock:
            if new_token > self.state.fencing_token:
                self.state.fencing_token = new_token
                self.save()

    def search_credits(self, query: str) -> list[CreditEntry]:
        q = query.strip().lower()
        with self._lock:
            if not q:
                return list(self.state.credits)
            return [
                c
                for c in self.state.credits
                if q in c.name.lower()
                or q in c.author.lower()
                or q in c.capability.lower()
                or any(q in t.lower() for t in c.tags)
            ]

    def build_lineage_prompt(self, task_context: str) -> str:
        """Inject core + recently learned accredited lineage, invariants, and dead ends into reasoning prompts."""
        with self._lock:
            core_credits = self.state.credits[:6]
            learned_credits = [c for c in self.state.credits[10:]][-6:]
            selected_credits = core_credits + learned_credits
            credits_block = "\n".join(
                f"- {c.name} ({c.author}): {c.capability} [{c.command_or_pattern}]"
                for c in selected_credits
            )
            recent_invs: list[str] = []
            for st in self.state.stages[-3:]:
                for inv in st.invariants_codified:
                    if inv not in recent_invs:
                        recent_invs.append(inv)
            inv_block = "\n".join(f"- {i}" for i in recent_invs[:10]) or "- None yet"

            dead_ends: list[str] = []
            for retro in list(self.state.retrospectives.values())[-3:]:
                for de in retro.ruled_out:
                    if de not in dead_ends:
                        dead_ends.append(de)
            dead_block = "\n".join(f"- {d}" for d in dead_ends[:8]) or "- None recorded"

            return (
                f"[FLOWMIND COGNITIVE BRAIN | {self.state.stage_label} | Stage {self.state.current_stage}]\n"
                f"Accredited Lineage:\n{credits_block}\n\n"
                f"Codified Invariants:\n{inv_block}\n\n"
                f"Ruled-Out Dead Ends:\n{dead_block}\n\n"
                f"Current Reasoning Context:\n{task_context}\n"
            )
