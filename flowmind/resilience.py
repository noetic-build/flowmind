"""Layer 5 & Layer 8 Resilience, Stampede Protection, DORA Telemetry, and Multi-Window SLO Burn Math."""

from __future__ import annotations

import math
import random
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Literal, TypeVar

T = TypeVar("T")

W3C_TRACEPARENT_RE = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$")


def full_jitter_backoff(
    attempt: int, base_seconds: float = 0.1, cap_seconds: float = 10.0, rng: random.Random | None = None
) -> float:
    """AWS Builders' Library full-jitter exponential backoff: random(0, min(cap, base * 2^attempt))."""
    if attempt < 0:
        raise ValueError("attempt must be >= 0")
    if base_seconds < 0.1:
        raise ValueError("base_seconds must be >= 0.1 (100ms) per resilience policy")
    rand = rng or random
    ceiling = min(cap_seconds, base_seconds * (2 ** min(attempt, 20)))
    return round(rand.uniform(0.0, ceiling), 6)


def xfetch_should_refresh(
    ttl_remaining: float,
    compute_delta: float,
    beta: float = 1.0,
    u: float | None = None,
) -> bool:
    """Probabilistic early cache expiration (XFetch): refresh if -delta * beta * ln(u) >= ttl_remaining."""
    if ttl_remaining <= 0.0:
        return True
    sample = u if u is not None else random.random()
    sample = max(1e-12, min(1.0, sample))
    return (-compute_delta * beta * math.log(sample)) >= ttl_remaining


class CircuitBreakerOpenError(RuntimeError):
    """Raised when circuit breaker is OPEN or half-open probe quota is exhausted."""


class CircuitBreaker:
    """Closed / Open / Half-Open circuit breaker with bounded half-open probe quota."""

    def __init__(
        self,
        failure_threshold: int = 5,
        recovery_timeout_seconds: float = 30.0,
        permitted_half_open_calls: int = 2,
    ) -> None:
        self.failure_threshold = max(1, failure_threshold)
        self.recovery_timeout_seconds = max(0.01, recovery_timeout_seconds)
        self.permitted_half_open_calls = max(1, permitted_half_open_calls)
        self.state: Literal["CLOSED", "OPEN", "HALF_OPEN"] = "CLOSED"
        self.failure_count = 0
        self.opened_at = 0.0
        self.half_open_calls = 0
        self.half_open_successes = 0

    def _maybe_transition_to_half_open(self, now: float) -> None:
        if self.state == "OPEN" and (now - self.opened_at) >= self.recovery_timeout_seconds:
            self.state = "HALF_OPEN"
            self.half_open_calls = 0
            self.half_open_successes = 0

    def call(self, fn: Callable[[], T], now: float | None = None) -> T:
        ts = now if now is not None else time.monotonic()
        self._maybe_transition_to_half_open(ts)

        if self.state == "OPEN":
            raise CircuitBreakerOpenError("Circuit breaker is OPEN; shedding load.")
        if self.state == "HALF_OPEN":
            if self.half_open_calls >= self.permitted_half_open_calls:
                raise CircuitBreakerOpenError("HALF_OPEN probe quota exhausted.")
            self.half_open_calls += 1

        try:
            result = fn()
        except Exception:
            self.failure_count += 1
            if self.state == "HALF_OPEN" or self.failure_count >= self.failure_threshold:
                self.state = "OPEN"
                self.opened_at = ts
            raise

        if self.state == "HALF_OPEN":
            self.half_open_successes += 1
            if self.half_open_successes >= self.permitted_half_open_calls:
                self.state = "CLOSED"
                self.failure_count = 0
        else:
            self.failure_count = 0
        return result


@dataclass(frozen=True)
class SLOBurnTier:
    name: str
    burn_multiplier: float
    budget_fraction: float
    long_window_hours: float
    short_window_hours: float
    severity: Literal["PAGE", "TICKET"]


# Google SRE Workbook canonical 30-day (720h) multi-window, multi-burn-rate matrix
CANONICAL_SLO_TIERS: tuple[SLOBurnTier, ...] = (
    SLOBurnTier("Fast Burn (Critical)", 14.4, 0.02, 1.0, 1.0 / 12.0, "PAGE"),
    SLOBurnTier("High Burn (Major)", 6.0, 0.05, 6.0, 0.5, "PAGE"),
    SLOBurnTier("Slow Burn (Chronic)", 1.0, 0.10, 72.0, 6.0, "TICKET"),
)


@dataclass
class SLOBurnEvaluation:
    tier_name: str
    burn_threshold_rate: float
    long_window_error_rate: float
    short_window_error_rate: float
    firing: bool
    notification: str


def evaluate_slo_burn(
    slo_target: float,
    long_window_error_rate: float,
    short_window_error_rate: float,
    tiers: tuple[SLOBurnTier, ...] = CANONICAL_SLO_TIERS,
) -> list[SLOBurnEvaluation]:
    """Evaluate multi-window, multi-burn-rate SLO alerting.

    For 99.9% SLO (error budget = 0.001 over 720h = 43.2 min), alert fires iff
    both long and short windows exceed (burn_multiplier * error_budget).
    """
    if not (0.0 < slo_target < 1.0):
        raise ValueError("slo_target must lie strictly in (0, 1)")
    error_budget = 1.0 - slo_target
    results: list[SLOBurnEvaluation] = []
    for t in tiers:
        threshold = round(t.burn_multiplier * error_budget, 8)
        firing = (long_window_error_rate >= threshold) and (short_window_error_rate >= threshold)
        results.append(
            SLOBurnEvaluation(
                tier_name=t.name,
                burn_threshold_rate=threshold,
                long_window_error_rate=long_window_error_rate,
                short_window_error_rate=short_window_error_rate,
                firing=firing,
                notification=t.severity if firing else "NONE",
            )
        )
    return results


def parse_or_mint_traceparent(header_value: str | None) -> tuple[str, str, str]:
    """Parse W3C traceparent or mint a fresh trace_id/span_id."""
    import secrets

    if header_value:
        m = W3C_TRACEPARENT_RE.match(header_value.strip())
        if m and m.group(1) != "0" * 32 and m.group(2) != "0" * 16:
            trace_id = m.group(1)
            new_span = secrets.token_hex(8)
            flags = m.group(3)
            return f"00-{trace_id}-{new_span}-{flags}", trace_id, new_span

    trace_id = secrets.token_hex(16)
    span_id = secrets.token_hex(8)
    return f"00-{trace_id}-{span_id}-01", trace_id, span_id


@dataclass
class DORAMetrics:
    commits_analyzed: int
    deployment_frequency_per_week: float
    change_fail_rate: float
    deployment_rework_rate: float
    lead_time_hours_estimate: float
    failed_recovery_hours_estimate: float
    profile_summary: str


def compute_dora_metrics(repo_path: str | Path, max_commits: int = 100) -> DORAMetrics:
    """Compute Five DORA Metrics from git history (revert/hotfix/rework ratios and cadence)."""
    root = Path(repo_path).resolve()
    try:
        proc = subprocess.run(
            ["git", "-C", str(root), "log", f"-n{max_commits}", "--format=%ct|%s"],
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        proc = None

    if proc is None or proc.returncode != 0 or not proc.stdout.strip():
        return DORAMetrics(0, 0.0, 0.0, 0.0, 0.0, 0.0, "No git history available")

    timestamps: list[int] = []
    fail_hits = 0
    rework_hits = 0
    for line in proc.stdout.splitlines():
        parts = line.split("|", 1)
        if len(parts) != 2:
            continue
        try:
            timestamps.append(int(parts[0]))
        except ValueError:
            continue
        msg = parts[1].lower()
        if any(k in msg for k in ("revert", "rollback", "hotfix")):
            fail_hits += 1
        if any(k in msg for k in ("fix", "patch", "rework", "bug_fix")):
            rework_hits += 1

    total = max(1, len(timestamps))
    span_weeks = max(1.0 / 7.0, (max(timestamps) - min(timestamps)) / (7 * 86400.0)) if len(timestamps) > 1 else 1.0
    freq = round(len(timestamps) / span_weeks, 2)
    cfr = round(fail_hits / total, 4)
    rework = round(rework_hits / total, 4)
    profile = "Elite-Aligned" if cfr <= 0.05 else ("High" if cfr <= 0.20 else "Needs Hardening")
    return DORAMetrics(
        commits_analyzed=len(timestamps),
        deployment_frequency_per_week=freq,
        change_fail_rate=cfr,
        deployment_rework_rate=rework,
        lead_time_hours_estimate=round(24.0 / max(1.0, freq), 2),
        failed_recovery_hours_estimate=0.5 if cfr <= 0.05 else 2.0,
        profile_summary=profile,
    )
