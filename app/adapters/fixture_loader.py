import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures"


def list_scenarios():
    return sorted(p.name.split(".")[0].replace("scenario-", "")
                  for p in FIXTURES.glob("scenario-*.compact.json"))


def load_scenario(sid):
    path = FIXTURES / f"scenario-{sid}.compact.json"
    if not path.exists():
        raise FileNotFoundError(sid)
    with open(path, encoding="utf-8") as fh:
        data = json.load(fh)

    start = datetime.fromisoformat(data["window"]["start"])
    end = datetime.fromisoformat(data["window"]["end"])
    ro = data["request_observations"]
    cols = ro["columns"]

    obs = []
    for n, row in enumerate(ro["rows"], start=1):
        rec = dict(zip(cols, row), id=f"REQ-{n:05d}")
        ts = start + timedelta(seconds=rec["timestamp"])
        rec["timestamp"] = ts.astimezone(timezone.utc).isoformat()  # stored in UTC
        obs.append(rec)

    seconds = (end - start).total_seconds()
    return {
        "id": sid,
        "title": data.get("title"),
        "window": data["window"],
        "window_seconds": seconds,
        "window_minutes": seconds / 60,
        "observations": obs,
        "raw": data,  # metric_series, log_lines, trace_spans, config_revisions (used later)
    }
