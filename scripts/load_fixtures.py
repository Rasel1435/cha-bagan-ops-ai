from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import select

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.database.models import FixtureRun, Incident, Service  # noqa: E402
from app.database.session import SessionLocal  # noqa: E402


class FixtureEntry(BaseModel):
    scenario: str = Field(min_length=1)
    fixture_version: str = Field(min_length=1)
    file: str = Field(min_length=1)


class FixtureManifest(BaseModel):
    fixtures: list[FixtureEntry] = Field(default_factory=list)


class ServiceFixture(BaseModel):
    name: str = Field(min_length=1)
    tier: str = "tier-1"
    owner_team: str = "sre"


class IncidentFixture(BaseModel):
    external_id: str = Field(min_length=1)
    service_name: str | None = None
    title: str = Field(min_length=1)
    severity: str = "sev2"
    status: str = "open"
    observed_at: datetime
    details: dict[str, Any] = Field(default_factory=dict)


class ScenarioPayload(BaseModel):
    services: list[ServiceFixture] = Field(default_factory=list)
    incidents: list[IncidentFixture] = Field(default_factory=list)


def load_all_fixtures(fixtures_dir: Path = REPO_ROOT / "fixtures") -> dict[str, Any]:
    index_path = fixtures_dir / "index.json"
    errors: list[str] = []
    ingested_count = 0

    if not index_path.exists():
        return {"ok": False, "errors": [f"Missing manifest: {index_path}"], "ingested": 0}

    raw_index = index_path.read_text(encoding="utf-8").strip()
    if not raw_index:
        return {"ok": False, "errors": [f"Empty manifest: {index_path}"], "ingested": 0}

    try:
        manifest = FixtureManifest.model_validate(json.loads(raw_index))
    except (json.JSONDecodeError, ValidationError) as exc:
        return {"ok": False, "errors": [f"Invalid index.json: {exc}"], "ingested": 0}

    with SessionLocal() as db:
        for entry in manifest.fixtures:
            target_file = fixtures_dir / entry.file
            if not target_file.exists():
                errors.append(f"[{entry.scenario}] Missing fixture file: {entry.file}")
                continue

            raw_bytes = target_file.read_bytes()
            content_hash = hashlib.sha256(raw_bytes).hexdigest()

            try:
                payload = ScenarioPayload.model_validate(json.loads(raw_bytes.decode("utf-8")))
            except (json.JSONDecodeError, ValidationError) as exc:
                errors.append(f"[{entry.scenario}] Schema error in {entry.file}: {exc}")
                continue

            services_by_name: dict[str, Service] = {}
            for svc_data in payload.services:
                existing_svc = db.scalar(select(Service).where(Service.name == svc_data.name))
                if existing_svc:
                    existing_svc.tier = svc_data.tier
                    existing_svc.owner_team = svc_data.owner_team
                    existing_svc.source_file = entry.file
                    existing_svc.scenario = entry.scenario
                    existing_svc.fixture_version = entry.fixture_version
                    services_by_name[svc_data.name] = existing_svc
                else:
                    new_svc = Service(
                        name=svc_data.name,
                        tier=svc_data.tier,
                        owner_team=svc_data.owner_team,
                        source_file=entry.file,
                        scenario=entry.scenario,
                        fixture_version=entry.fixture_version,
                    )
                    db.add(new_svc)
                    db.flush()
                    services_by_name[svc_data.name] = new_svc
                ingested_count += 1

            for inc_data in payload.incidents:
                svc_id = None
                if inc_data.service_name:
                    svc = services_by_name.get(inc_data.service_name) or db.scalar(
                        select(Service).where(Service.name == inc_data.service_name)
                    )
                    if svc:
                        svc_id = svc.id

                existing_inc = db.scalar(
                    select(Incident).where(
                        Incident.external_id == inc_data.external_id,
                        Incident.scenario == entry.scenario,
                    )
                )
                if existing_inc:
                    existing_inc.service_id = svc_id
                    existing_inc.title = inc_data.title
                    existing_inc.severity = inc_data.severity
                    existing_inc.status = inc_data.status
                    existing_inc.observed_at = inc_data.observed_at
                    existing_inc.details = inc_data.details
                    existing_inc.source_file = entry.file
                    existing_inc.fixture_version = entry.fixture_version
                else:
                    db.add(
                        Incident(
                            external_id=inc_data.external_id,
                            service_id=svc_id,
                            title=inc_data.title,
                            severity=inc_data.severity,
                            status=inc_data.status,
                            observed_at=inc_data.observed_at,
                            details=inc_data.details,
                            source_file=entry.file,
                            scenario=entry.scenario,
                            fixture_version=entry.fixture_version,
                        )
                    )
                ingested_count += 1

            db.add(
                FixtureRun(
                    scenario=entry.scenario,
                    fixture_version=entry.fixture_version,
                    source_file=entry.file,
                    content_hash=content_hash,
                    records_ingested=len(payload.services) + len(payload.incidents),
                )
            )

        db.commit()

    return {"ok": len(errors) == 0, "errors": errors, "ingested": ingested_count}


if __name__ == "__main__":
    result = load_all_fixtures()
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["ok"] else 1)