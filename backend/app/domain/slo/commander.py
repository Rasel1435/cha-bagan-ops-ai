from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any


@dataclass(frozen=True)
class AttributionDecision:
    status: str  # "ATTRIBUTED" or "NEEDS_REVIEW"
    object_kind: str | None
    object_name: str | None
    field: str | None
    previous_value: str | None
    current_value: str | None
    change_event: str | None
    reason: str
    ruled_out: list[str]
    evidence_refs: list[str]


@dataclass(frozen=True)
class SafetyGateDecision:
    allowed_auto_execute: bool
    requires_approval: bool
    escalate: bool
    ladder_level: str
    reason: str
    blocking_guard: str | None


def attribute_root_cause(
    *,
    revision: dict[str, Any] | None,
    metrics: list[dict[str, Any]],
    logs: list[dict[str, Any]],
    spans: list[dict[str, Any]],
) -> AttributionDecision:
    metric_names = {str(m.get("name", "")) for m in metrics}
    has_pool_overflow = (
        "upstream_cx_overflow" in metric_names
        or "upstream_rq_pending_overflow" in metric_names
    )

    if not revision or not has_pool_overflow or not spans:
        missing = []
        if not revision:
            missing.append("configuration_revision")
        if not has_pool_overflow:
            missing.append("pool_overflow_metric")
        if not spans:
            missing.append("trace_span")
        return AttributionDecision(
            status="NEEDS_REVIEW",
            object_kind=None,
            object_name=None,
            field=None,
            previous_value=None,
            current_value=None,
            change_event=None,
            reason=f"Insufficient evidence to attribute safely; missing: {', '.join(missing)}",
            ruled_out=["unverified_service_restart"],
            evidence_refs=[str(s.get("span_id", "")) for s in spans if s.get("span_id")],
        )

    return AttributionDecision(
        status="ATTRIBUTED",
        object_kind=str(revision.get("object_kind", "DestinationRule")),
        object_name=str(revision.get("object_name", "")),
        field=str(revision.get("field", "")),
        previous_value=str(revision.get("previous_value", "")),
        current_value=str(revision.get("current_value", "")),
        change_event=str(revision.get("commit_sha", "")),
        reason="Connection pool limit reduction correlated with upstream overflow metrics and trace evidence.",
        ruled_out=[
            "caller_pod_restart: healthy pods do not resolve upstream connection pool cap",
            "callee_full_crash: upstream pool overflow indicates limit constriction rather than process down",
        ],
        evidence_refs=[
            *[str(m.get("name", "")) for m in metrics if m.get("name")],
            *[str(s.get("span_id", "")) for s in spans if s.get("span_id")],
            *[str(l.get("trace_id", "")) for l in logs if l.get("trace_id")],
        ],
    )


def evaluate_remediation_safety(
    *,
    committed_at: datetime | None,
    is_emergency: bool,
    gitops_self_heal: bool,
    is_idempotent: bool,
    is_reversible: bool,
    now: datetime | None = None,
) -> SafetyGateDecision:
    ref_now = now or datetime.now(timezone.utc)
    recent_human_change = False
    if committed_at is not None:
        obs = committed_at if committed_at.tzinfo is not None else committed_at.replace(tzinfo=timezone.utc)
        age_minutes = (ref_now - obs).total_seconds() / 60.0
        recent_human_change = 0.0 <= age_minutes <= 30.0

    if gitops_self_heal:
        return SafetyGateDecision(
            allowed_auto_execute=False,
            requires_approval=True,
            escalate=True,
            ladder_level="escalate-to-human",
            reason="GitOps self-heal is enabled on target path; out-of-band remediation risks controller fight.",
            blocking_guard="gitops_self_heal_ownership",
        )

    if recent_human_change or is_emergency:
        return SafetyGateDecision(
            allowed_auto_execute=False,
            requires_approval=True,
            escalate=False,
            ladder_level="roll-back",
            reason="Target change is a recent human edit (<=30m) or declared emergency; human approval required.",
            blocking_guard="human_recency_or_emergency_guard",
        )

    if not (is_idempotent and is_reversible):
        return SafetyGateDecision(
            allowed_auto_execute=False,
            requires_approval=True,
            escalate=False,
            ladder_level="roll-back",
            reason="Action is not both idempotent and reversible; holding for human approval.",
            blocking_guard="idempotency_reversibility_guard",
        )

    return SafetyGateDecision(
        allowed_auto_execute=True,
        requires_approval=False,
        escalate=False,
        ladder_level="roll-back",
        reason="Action is idempotent, reversible, and outside recent human/emergency/self-heal guards.",
        blocking_guard=None,
    )