from __future__ import annotations
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Iterable, Mapping

@dataclass(frozen=True)
class SloEvaluation:
    service_name: str
    slo_target: float
    window_hours: float
    sli_compliance: float
    error_budget_total: float
    error_budget_remaining_ratio: float
    burn_rate: float
    alert_severity: str


def evaluate_slo(
    *,
    service_name: str,
    slo_target: float,
    error_rate: float,
    window_hours: float = 24.0,
) -> SloEvaluation:
    if not (0.0 < slo_target < 1.0):
        raise ValueError("slo_target must be between 0 and 1 (exclusive)")
    if error_rate < 0.0:
        raise ValueError("error_rate cannot be negative")
    if window_hours <= 0.0:
        raise ValueError("window_hours must be positive")

    clamped_error_rate = min(error_rate, 1.0)
    sli_compliance = round(1.0 - clamped_error_rate, 6)
    error_budget_total = round(1.0 - slo_target, 6)
    burn_rate = round(clamped_error_rate / error_budget_total, 4)

    budget_consumed_ratio = min(
        1.0,
        (clamped_error_rate * (window_hours / (30.0 * 24.0))) / error_budget_total,
    )
    error_budget_remaining_ratio = round(1.0 - budget_consumed_ratio, 6)

    if burn_rate >= 14.4:
        alert_severity = "page-critical"
    elif burn_rate >= 6.0:
        alert_severity = "page-high"
    elif burn_rate >= 1.0:
        alert_severity = "ticket-warn"
    else:
        alert_severity = "healthy"

    return SloEvaluation(
        service_name=service_name,
        slo_target=slo_target,
        window_hours=window_hours,
        sli_compliance=sli_compliance,
        error_budget_total=error_budget_total,
        error_budget_remaining_ratio=error_budget_remaining_ratio,
        burn_rate=burn_rate,
        alert_severity=alert_severity,
    )


def extract_error_rate_from_details(details: dict[str, object] | None, fallback: float = 0.0) -> float:
    if not details:
        return fallback
    raw_rate = details.get("error_rate")
    if isinstance(raw_rate, (int, float)) and not isinstance(raw_rate, bool):
        return float(raw_rate)
    return fallback


def default_window_hours(observed_at: datetime | None, now: datetime | None = None) -> float:
    if observed_at is None:
        return 24.0
    ref_now = now or datetime.now(timezone.utc)
    obs = observed_at if observed_at.tzinfo is not None else observed_at.replace(tzinfo=timezone.utc)
    elapsed_hours = (ref_now - obs).total_seconds() / 3600.0
    return round(max(elapsed_hours, 1.0), 2)





@dataclass(frozen=True)
class ExclusionSummary:
    canary_excluded: int
    rate_limited_excluded: int
    retry_excluded: int
    user_visible_total: int
    user_visible_failures: int
    user_visible_error_rate: float
    sli_without_canary_exclusion: float
    sli_without_rate_limit_exclusion: float
    sli_without_retry_exclusion: float


@dataclass(frozen=True)
class MultiWindowBurnResult:
    long_window: str
    short_window: str
    long_burn_rate: float
    short_burn_rate: float
    sustained_tier: str | None
    threshold_used: float


def compute_user_visible_sli(
    rows: Iterable[Mapping[str, object]],
    *,
    exclude_canary: bool = True,
    exclude_rate_limited: bool = True,
    exclude_retries: bool = True,
) -> tuple[float, ExclusionSummary]:
    raw_rows = list(rows)
    total_raw = len(raw_rows)
    raw_failures = sum(1 for r in raw_rows if r.get("outcome") != "success")

    canary_excluded = sum(1 for r in raw_rows if bool(r.get("is_canary")))
    rate_limited_excluded = sum(
        1 for r in raw_rows if bool(r.get("mesh_rejected")) or r.get("status_code") == 429
    )
    retry_excluded = sum(
        1 for r in raw_rows
        if int(r.get("attempt_number", 1) or 1) > 1 and r.get("outcome") != "success"
    )

    kept_rows = []
    for r in raw_rows:
        if exclude_canary and bool(r.get("is_canary")):
            continue
        if exclude_rate_limited and (bool(r.get("mesh_rejected")) or r.get("status_code") == 429):
            continue
        if exclude_retries and int(r.get("attempt_number", 1) or 1) > 1 and r.get("outcome") != "success":
            continue
        kept_rows.append(r)

    uv_total = len(kept_rows)
    uv_failures = sum(1 for r in kept_rows if r.get("outcome") != "success")
    uv_error_rate = (uv_failures / uv_total) if uv_total > 0 else 0.0
    sli = round(max(0.0, 1.0 - uv_error_rate), 6)

    def _sli_with(drop_canary: bool, drop_rl: bool, drop_retry: bool) -> float:
        sub = [
            r for r in raw_rows
            if not (drop_canary and bool(r.get("is_canary")))
            and not (drop_rl and (bool(r.get("mesh_rejected")) or r.get("status_code") == 429))
            and not (drop_retry and int(r.get("attempt_number", 1) or 1) > 1 and r.get("outcome") != "success")
        ]
        if not sub:
            return 1.0
        fails = sum(1 for r in sub if r.get("outcome") != "success")
        return round(max(0.0, 1.0 - (fails / len(sub))), 6)

    summary = ExclusionSummary(
        canary_excluded=canary_excluded,
        rate_limited_excluded=rate_limited_excluded,
        retry_excluded=retry_excluded,
        user_visible_total=uv_total,
        user_visible_failures=uv_failures,
        user_visible_error_rate=round(uv_error_rate, 6),
        sli_without_canary_exclusion=_sli_with(False, exclude_rate_limited, exclude_retries),
        sli_without_rate_limit_exclusion=_sli_with(exclude_canary, False, exclude_retries),
        sli_without_retry_exclusion=_sli_with(exclude_canary, exclude_rate_limited, False),
    )
    return sli, summary


def evaluate_burn_ladder(
    *,
    long_error_rate: float,
    short_error_rate: float,
    slo_target: float = 0.999,
) -> MultiWindowBurnResult:
    budget = max(1e-9, 1.0 - slo_target)
    long_burn = round(max(0.0, long_error_rate) / budget, 4)
    short_burn = round(max(0.0, short_error_rate) / budget, 4)

    tiers = [
        ("tier-1", "1h", "5m", 14.4),
        ("tier-2", "6h", "30m", 6.0),
        ("tier-3", "1d", "2h", 3.0),
        ("tier-4", "3d", "6h", 1.0),
    ]
    for name, lw, sw, thresh in tiers:
        if long_burn >= thresh and short_burn >= thresh:
            return MultiWindowBurnResult(
                long_window=lw,
                short_window=sw,
                long_burn_rate=long_burn,
                short_burn_rate=short_burn,
                sustained_tier=name,
                threshold_used=thresh,
            )

    return MultiWindowBurnResult(
        long_window="1h",
        short_window="5m",
        long_burn_rate=long_burn,
        short_burn_rate=short_burn,
        sustained_tier=None,
        threshold_used=14.4,
    )


def compute_retry_amplification(
    *,
    internal_error_rate: float,
    user_visible_error_rate: float,
) -> float:
    if user_visible_error_rate <= 0.0:
        return 1.0
    return round(max(1.0, internal_error_rate / user_visible_error_rate), 4)