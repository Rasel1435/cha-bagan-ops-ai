from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database.models import Incident, Service
from app.domain.slo import (
    SloEvaluation,
    default_window_hours,
    evaluate_slo,
    extract_error_rate_from_details,
)


def evaluate_service_slo(
    db: Session,
    service_name: str,
    slo_target: float = 0.999,
) -> SloEvaluation | None:
    service = db.scalar(select(Service).where(Service.name == service_name))
    if service is None:
        return None

    latest_incident = db.scalar(
        select(Incident)
        .where(Incident.service_id == service.id)
        .order_by(Incident.observed_at.desc(), Incident.id.desc())
    )

    error_rate = extract_error_rate_from_details(
        latest_incident.details if latest_incident else None,
        fallback=0.0,
    )
    window_hours = default_window_hours(
        latest_incident.observed_at if latest_incident else None
    )

    return evaluate_slo(
        service_name=service.name,
        slo_target=slo_target,
        error_rate=error_rate,
        window_hours=window_hours,
    )