from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import Depends, FastAPI, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Incident, IncidentEvent, RemediationAction, Service
from app.database.session import get_db
from app.domain.slo.commander import evaluate_remediation_safety
from app.services.slo_service import evaluate_service_slo

app = FastAPI(title="Cha-Bagan Ops AI")


class ActionRequest(BaseModel):
    action_type: str = Field(min_length=1, max_length=80)
    target: str = Field(min_length=1, max_length=200)
    actor: str = Field(default="sre-operator", min_length=1, max_length=120)
    idempotency_key: str = Field(min_length=1, max_length=160)
    is_idempotent: bool = True
    is_reversible: bool = True
    is_emergency: bool = False
    gitops_self_heal: bool = False
    committed_at: datetime | None = None
    approved: bool = False


class VerificationRequest(BaseModel):
    recovered: bool
    actor: str = Field(default="sre-operator", min_length=1, max_length=120)
    note: str = Field(default="Indicator check completed", min_length=1)


class ClosureRequest(BaseModel):
    actor: str = Field(default="sre-operator", min_length=1, max_length=120)
    error_budget_consumed: float = Field(default=0.0164, ge=0.0, le=1.0)
    note: str = Field(default="Human verified recovery and closed incident", min_length=1)


def _record_event(
    db: Session,
    *,
    incident_id: int,
    event_type: str,
    actor: str,
    note: str,
    payload: dict[str, Any] | None = None,
) -> IncidentEvent:
    ev = IncidentEvent(
        incident_id=incident_id,
        event_type=event_type,
        actor=actor,
        note=note,
        payload=payload or {},
    )
    db.add(ev)
    return ev


@app.get("/slo/{service_name}")
def get_service_slo(
    service_name: str,
    slo_target: float = Query(default=0.999, gt=0.0, lt=1.0),
    db: Session = Depends(get_db),
) -> dict[str, object]:
    result = evaluate_service_slo(db=db, service_name=service_name, slo_target=slo_target)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Service '{service_name}' not found")
    return {
        "service_name": result.service_name,
        "slo_target": result.slo_target,
        "window_hours": result.window_hours,
        "sli_compliance": result.sli_compliance,
        "error_budget_total": result.error_budget_total,
        "error_budget_remaining_ratio": result.error_budget_remaining_ratio,
        "burn_rate": result.burn_rate,
        "alert_severity": result.alert_severity,
    }


@app.post("/incidents/{incident_id}/actions", status_code=200)
def execute_incident_action(
    incident_id: int,
    req: ActionRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found")

    # 1. Check idempotency key first before mutating state
    existing = db.scalar(
        select(RemediationAction).where(RemediationAction.idempotency_key == req.idempotency_key)
    )
    if existing is not None:
        existing.execution_count += 1
        _record_event(
            db,
            incident_id=incident.id,
            event_type="action_replayed",
            actor=req.actor,
            note=f"Suppressed duplicate replay for idempotency_key='{req.idempotency_key}'",
            payload={
                "idempotency_key": req.idempotency_key,
                "execution_count": existing.execution_count,
            },
        )
        db.commit()
        db.refresh(existing)
        return {
            "replayed": True,
            "idempotency_key": existing.idempotency_key,
            "action_type": existing.action_type,
            "target": existing.target,
            "status": existing.status,
            "execution_count": existing.execution_count,
            "outcome_summary": existing.outcome_summary,
        }

    # 2. Evaluate safety guardrails
    gate = evaluate_remediation_safety(
        committed_at=req.committed_at,
        is_emergency=req.is_emergency,
        gitops_self_heal=req.gitops_self_heal,
        is_idempotent=req.is_idempotent,
        is_reversible=req.is_reversible,
        now=datetime.now(timezone.utc),
    )

    if not gate.allowed_auto_execute and not req.approved:
        next_status = "ESCALATED" if gate.escalate else "AWAITING_APPROVAL"
        incident.status = next_status
        _record_event(
            db,
            incident_id=incident.id,
            event_type="incident_escalated" if gate.escalate else "approval_requested",
            actor=req.actor,
            note=gate.reason,
            payload={
                "blocking_guard": gate.blocking_guard,
                "ladder_level": gate.ladder_level,
                "target": req.target,
            },
        )
        db.commit()
        raise HTTPException(
            status_code=409,
            detail={
                "error": "APPROVAL_OR_GUARD_REQUIRED",
                "message": gate.reason,
                "blocking_guard": gate.blocking_guard,
                "incident_status": incident.status,
            },
        )

    action = RemediationAction(
        incident_id=incident.id,
        idempotency_key=req.idempotency_key,
        action_type=req.action_type,
        target=req.target,
        status="EXECUTED",
        execution_count=1,
        outcome_summary=f"Executed '{req.action_type}' on '{req.target}' ({gate.ladder_level})",
    )
    db.add(action)
    incident.status = "VERIFYING"
    _record_event(
        db,
        incident_id=incident.id,
        event_type="action_executed",
        actor=req.actor,
        note=action.outcome_summary,
        payload={
            "idempotency_key": req.idempotency_key,
            "target": req.target,
            "ladder_level": gate.ladder_level,
        },
    )
    db.commit()
    db.refresh(action)
    return {
        "replayed": False,
        "idempotency_key": action.idempotency_key,
        "action_type": action.action_type,
        "target": action.target,
        "status": action.status,
        "execution_count": action.execution_count,
        "outcome_summary": action.outcome_summary,
        "incident_status": incident.status,
    }


@app.post("/incidents/{incident_id}/verification", status_code=200)
def record_verification(
    incident_id: int,
    req: VerificationRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found")

    if req.recovered:
        incident.status = "VERIFYING"
        _record_event(
            db,
            incident_id=incident.id,
            event_type="recovery_verified",
            actor=req.actor,
            note=req.note,
            payload={"recovered": True},
        )
    else:
        incident.status = "PLANNING"
        _record_event(
            db,
            incident_id=incident.id,
            event_type="verification_failed",
            actor=req.actor,
            note=req.note,
            payload={"recovered": False},
        )

    db.commit()
    return {
        "incident_id": incident.id,
        "status": incident.status,
        "recovered": req.recovered,
        "note": req.note,
    }


@app.post("/incidents/{incident_id}/closure", status_code=200)
def close_incident(
    incident_id: int,
    req: ClosureRequest,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found")

    has_verification = db.scalar(
        select(IncidentEvent.id).where(
            IncidentEvent.incident_id == incident.id,
            IncidentEvent.event_type == "recovery_verified",
        )
    )
    if has_verification is None:
        _record_event(
            db,
            incident_id=incident.id,
            event_type="closure_refused",
            actor=req.actor,
            note="Closure refused because no recovery_verified event has been recorded",
        )
        db.commit()
        raise HTTPException(
            status_code=409,
            detail={
                "error": "VERIFICATION_REQUIRED",
                "message": "Cannot close incident before a recovery_verified event is recorded.",
                "current_status": incident.status,
            },
        )

    incident.status = "RESOLVED"
    details = dict(incident.details or {})
    details["error_budget_consumed"] = req.error_budget_consumed
    incident.details = details

    _record_event(
        db,
        incident_id=incident.id,
        event_type="incident_resolved",
        actor=req.actor,
        note=req.note,
        payload={"error_budget_consumed": req.error_budget_consumed},
    )
    db.commit()
    return {
        "incident_id": incident.id,
        "status": incident.status,
        "error_budget_consumed": req.error_budget_consumed,
        "note": req.note,
    }


@app.get("/incidents/{incident_id}/history")
def get_incident_history(
    incident_id: int,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    incident = db.get(Incident, incident_id)
    if incident is None:
        raise HTTPException(status_code=404, detail=f"Incident '{incident_id}' not found")

    events = db.scalars(
        select(IncidentEvent)
        .where(IncidentEvent.incident_id == incident.id)
        .order_by(IncidentEvent.id.asc())
    ).all()
    actions = db.scalars(
        select(RemediationAction)
        .where(RemediationAction.incident_id == incident.id)
        .order_by(RemediationAction.id.asc())
    ).all()

    return {
        "incident_id": incident.id,
        "status": incident.status,
        "events": [
            {
                "id": e.id,
                "event_type": e.event_type,
                "actor": e.actor,
                "note": e.note,
                "payload": e.payload,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
        "remediation_actions": [
            {
                "id": a.id,
                "idempotency_key": a.idempotency_key,
                "action_type": a.action_type,
                "target": a.target,
                "status": a.status,
                "execution_count": a.execution_count,
                "outcome_summary": a.outcome_summary,
            }
            for a in actions
        ],
    }