"""Gen 3: Deterministic Reflex Coach (microsecond telemetry, Bigram Jaccard, SHA-256 window, CAS swap)."""

from __future__ import annotations

import hashlib
import math
import re
import threading
import time
from collections import Counter, deque

from flowmind.schemas import (
    BenchSwapEvent,
    CoachMetrics,
    ReflexDecision,
    RFC6902Op,
    StintState,
)
from flowmind.snapshot import SnapshotHandle, SnapshotManager
from flowmind.state_bus import CASStateBus

ROSTER = ["Coder-Alpha", "Coder-Beta", "Coder-Gamma", "Coder-Delta"]


def _tokenize_bigrams(text: str) -> Counter[tuple[str, str]]:
    words = re.findall(r"[a-z0-9_]+", text.lower())
    if len(words) < 2:
        return Counter((w, "") for w in words)
    return Counter((words[i], words[i + 1]) for i in range(len(words) - 1))


def bigram_jaccard(text_a: str, text_b: str) -> float:
    """Compute Ruzicka (weighted multiset) Bigram Jaccard similarity in [0.0, 1.0].

    Satisfies identity J(A, A) = 1.0, symmetry J(A, B) = J(B, A), and
    preserves token multiplicity unlike unweighted set Jaccard.
    """
    if not text_a.strip() or not text_b.strip():
        return 0.0
    a = _tokenize_bigrams(text_a)
    b = _tokenize_bigrams(text_b)
    if not a and not b:
        return 0.0
    keys = set(a.keys()) | set(b.keys())
    inter = sum(min(a[k], b[k]) for k in keys)
    union = sum(max(a[k], b[k]) for k in keys)
    return round(inter / union, 4) if union > 0 else 0.0


def hash_action(tool_name: str, target: str, args_summary: str = "") -> str:
    payload = f"{tool_name}|{target}|{args_summary}".encode("utf-8")
    return hashlib.sha256(payload).hexdigest()[:12]


class ReflexCoach:
    """Deterministic microsecond reflex coach running after every agent turn.

    Formula:
        S_health = 0.40 * S_rep + 0.35 * S_stag + 0.25 * S_cycle
    Swap triggers when:
        S_health < 0.50 OR stint_steps >= 15 OR stint_tokens >= 12000
    """

    HEALTH_THRESHOLD = 0.50
    STINT_STEP_LIMIT = 15
    STINT_TOKEN_LIMIT = 12000
    STAG_SIMILARITY_CUTOFF = 0.85

    def __init__(
        self,
        state_bus: CASStateBus | None = None,
        snapshot_mgr: SnapshotManager | None = None,
        initial_fencing_token: int = 4902,
    ) -> None:
        self.state_bus = state_bus or CASStateBus(initial_token=initial_fencing_token)
        self.snapshot_mgr = snapshot_mgr
        self._active_snapshot: SnapshotHandle | None = None
        self._player_idx = 0
        self.stint = StintState(
            stint_id=1,
            tier=2,
            active_player=ROSTER[0],
            fencing_token=self.state_bus.max_accepted_token,
            stint_steps=0,
            total_steps=0,
            stint_tokens=0,
        )
        self._action_window: deque[str] = deque(maxlen=10)
        self._target_window: deque[str] = deque(maxlen=8)
        self._prev_thought: str = ""
        self._stagnant_streak: int = 0
        self._lock = threading.Lock()
        self.history: list[float] = []
        self.logs: list[str] = [
            "SYSTEM: FlowMind Deterministic Reflex Coach runtime online.",
            f"STATE_BUS: RFC 6902 CAS bus connected (backend={self.state_bus.backend}, token=#{self.stint.fencing_token}).",
            f"ROSTER: Active stint #1: {self.stint.active_player} (Tier {self.stint.tier}, 1-hr KV cache).",
        ]

    def attach_snapshot(self, handle: SnapshotHandle) -> None:
        self._active_snapshot = handle

    def _compute_s_rep(self) -> tuple[float, int]:
        if len(self._action_window) <= 1:
            return 1.0, 0
        counts = Counter(self._action_window)
        collisions = sum(c - 1 for c in counts.values() if c > 1)
        n = len(self._action_window)
        # Blend collision penalty with normalized Shannon diversity
        if len(counts) == 1 and n >= 2:
            return 0.0, collisions
        h = 0.0
        for c in counts.values():
            p = c / n
            h -= p * math.log2(p)
        max_h = math.log2(n)
        diversity = h / max_h if max_h > 0 else 1.0
        collision_penalty = min(1.0, collisions / max(1, n - 1))
        s_rep = max(0.0, min(1.0, 0.5 * diversity + 0.5 * (1.0 - collision_penalty)))
        return round(s_rep, 4), collisions

    def _compute_s_stag(self, thought: str) -> tuple[float, float]:
        if not self._prev_thought:
            self._prev_thought = thought
            return 0.95, 0.0
        sim = bigram_jaccard(self._prev_thought, thought)
        self._prev_thought = thought
        if sim >= self.STAG_SIMILARITY_CUTOFF:
            self._stagnant_streak += 1
            return 0.0, sim
        self._stagnant_streak = 0
        # Continuous C0 curve reaching 0.0 exactly as sim -> 0.85
        ratio = sim / self.STAG_SIMILARITY_CUTOFF
        s_stag = max(0.0, min(1.0, 1.0 - ratio * ratio))
        return round(s_stag, 4), sim

    def _compute_s_cycle(self) -> tuple[float, bool]:
        seq = list(self._target_window)
        n = len(seq)
        for period in (2, 3, 4):
            if n >= period * 2:
                tail = seq[-period:]
                prev = seq[-2 * period : -period]
                if tail == prev and len(set(tail)) > 1:
                    return round(max(0.0, 1.0 - 0.80), 4), True
        return 1.0, False

    def evaluate_turn(
        self,
        tool_name: str,
        target: str,
        thought: str,
        args_summary: str = "",
        tokens_used: int = 250,
        milestone: str | None = None,
    ) -> ReflexDecision:
        if tokens_used < 0:
            raise ValueError("tokens_used cannot be negative")
        with self._lock:
            return self._evaluate_turn_unlocked(
                tool_name=tool_name,
                target=target,
                thought=thought,
                args_summary=args_summary,
                tokens_used=tokens_used,
                milestone=milestone,
            )

    def _evaluate_turn_unlocked(
        self,
        tool_name: str,
        target: str,
        thought: str,
        args_summary: str,
        tokens_used: int,
        milestone: str | None,
    ) -> ReflexDecision:
        t0 = time.perf_counter_ns()

        self.stint.total_steps += 1
        self.stint.stint_steps += 1
        self.stint.stint_tokens += tokens_used

        h_action = hash_action(tool_name, target, args_summary)
        self._action_window.append(h_action)
        self._target_window.append(target)

        s_rep, collisions = self._compute_s_rep()
        s_stag, sim = self._compute_s_stag(thought)
        s_cycle, cycle_detected = self._compute_s_cycle()

        s_health = round(0.40 * s_rep + 0.35 * s_stag + 0.25 * s_cycle, 4)
        self.history.append(s_health)
        if len(self.history) > 30:
            self.history.pop(0)

        latency_us = round((time.perf_counter_ns() - t0) / 1000.0, 2)
        metrics = CoachMetrics(
            s_rep=s_rep,
            s_stag=s_stag,
            s_cycle=s_cycle,
            s_health=s_health,
            hash_collisions=collisions,
            bigram_similarity=sim,
            cycle_detected=cycle_detected,
            latency_us=latency_us,
        )

        trip_reason: str | None = None
        if s_health < self.HEALTH_THRESHOLD:
            trip_reason = f"S_health={s_health:.3f} < {self.HEALTH_THRESHOLD:.2f}"
        elif s_rep == 0.0 and len(self._action_window) >= 3:
            trip_reason = f"RETRY_STORM: S_rep=0.000 over {len(self._action_window)} turns"
        elif self._stagnant_streak >= 2:
            trip_reason = f"STAGNATION_LOCK: Bigram Jaccard={sim:.3f} >= {self.STAG_SIMILARITY_CUTOFF} for {self._stagnant_streak} turns"
        elif cycle_detected:
            trip_reason = f"OSCILLATION_CYCLE: periodic target cycle detected (S_cycle={s_cycle:.2f})"
        elif self.stint.stint_steps >= self.STINT_STEP_LIMIT:
            trip_reason = f"stint_steps={self.stint.stint_steps} >= {self.STINT_STEP_LIMIT}"
        elif self.stint.stint_tokens >= self.STINT_TOKEN_LIMIT:
            trip_reason = f"stint_tokens={self.stint.stint_tokens} >= {self.STINT_TOKEN_LIMIT}"

        turn_logs: list[str] = []
        if trip_reason is None:
            msg = (
                f"REFLEX Step {self.stint.total_steps}: "
                f"S_health={s_health:.3f} (S_rep={s_rep:.2f}, S_stag={s_stag:.2f}, S_cycle={s_cycle:.2f}) "
                f"in {latency_us} μs -> NOMINAL"
            )
            turn_logs.append(msg)
            self.logs.append(msg)
            if len(self.logs) > 500:
                self.logs = self.logs[-500:]
            if milestone:
                self.state_bus.commit_patch(
                    self.stint.fencing_token,
                    [RFC6902Op(op="add", path="/verified_milestones/-", value=milestone)],
                )
            return ReflexDecision(
                step=self.stint.total_steps,
                decision="RETAIN_PLAYER",
                metrics=metrics,
                stint=self.stint.model_copy(),
                swap_event=None,
                log_lines=turn_logs,
            )

        # Execute 4-step atomic bench swap
        old_player = self.stint.active_player
        old_token = self.stint.fencing_token
        old_tier = self.stint.tier

        # 1. Monotonic CAS fencing token increment
        new_token = self.state_bus.acquire_next_fencing_token()

        # 2. CoW snapshot rollback if attached
        rollback_ms = 0.0
        if self.snapshot_mgr is not None and self._active_snapshot is not None:
            rollback_ms = self.snapshot_mgr.rollback(self._active_snapshot)

        # 3. Distill private scratchpad into RFC 6902 patch on State Bus
        next_player_idx = (self._player_idx + 1) % len(ROSTER)
        new_player = ROSTER[next_player_idx]
        new_tier = min(3, old_tier + 1) if s_health < self.HEALTH_THRESHOLD else old_tier
        dead_end_note = f"Stint #{self.stint.stint_id} ({old_player}) swapped: {trip_reason} on target '{target}'"
        patch_ops = [
            RFC6902Op(op="add", path="/dead_ends_log/-", value=dead_end_note),
            RFC6902Op(op="replace", path="/ast/state", value="BENCH_ROTATED"),
            RFC6902Op(
                op="replace",
                path="/active_stint",
                value={
                    "stint_id": self.stint.stint_id + 1,
                    "player": new_player,
                    "tier": new_tier,
                    "kv_cache_ttl": 3600,
                },
            ),
        ]
        if milestone:
            patch_ops.append(RFC6902Op(op="add", path="/verified_milestones/-", value=milestone))
        self.state_bus.commit_patch(new_token, patch_ops)

        # 4. Dispatch warm bench player & reset stint counters atomically after CAS commit
        self._player_idx = next_player_idx
        swap_event = BenchSwapEvent(
            old_player=old_player,
            new_player=new_player,
            old_fencing_token=old_token,
            new_fencing_token=new_token,
            old_tier=old_tier,
            new_tier=new_tier,
            reason=trip_reason,
            rollback_ms=rollback_ms,
            patch_ops=patch_ops,
        )

        self.stint.stint_id += 1
        self.stint.active_player = new_player
        self.stint.fencing_token = new_token
        self.stint.tier = new_tier  # type: ignore[assignment]
        self.stint.stint_steps = 0
        self.stint.stint_tokens = 0
        self._action_window.clear()
        self._target_window.clear()
        self._prev_thought = ""
        self._stagnant_streak = 0

        turn_logs.extend(
            [
                f"SWAP: CRITICAL ({trip_reason}). Triggering 4-step bench substitution.",
                f"FENCE: Monotonic CAS Fencing #{old_token} -> #{new_token} (Split-brain prevented).",
                f"COW: CoW snapshot rollback completed in {rollback_ms:.3f} ms.",
                f"PATCH: RFC 6902 Patch committed ({len(patch_ops)} ops, rev={self.state_bus.revision}).",
                f"ROSTER: Substituted {old_player} -> {new_player} (Tier {new_tier}, 1-hr KV cache handoff).",
            ]
        )
        self.logs.extend(turn_logs)
        if len(self.logs) > 500:
            self.logs = self.logs[-500:]
        return ReflexDecision(
            step=self.stint.total_steps,
            decision="DISPATCH_BENCH",
            metrics=metrics,
            stint=self.stint.model_copy(),
            swap_event=swap_event,
            log_lines=turn_logs,
        )
