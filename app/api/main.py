from pathlib import Path

import yaml
from fastapi import FastAPI, HTTPException

from app.adapters.fixture_loader import list_scenarios, load_scenario
from app.adapters.reasoning_rules import RulesReasoning
from app.core.attribution import attribute
from app.core.slo import budget_status, compute_indicator, evaluate_ladder

CONFIG_PATH = Path(__file__).resolve().parents[2] / "config" / "config.yaml"

app = FastAPI(title="CHA-BAGAN OPS AI")


def load_config() -> dict:
    # Read on every request, so config changes apply without a restart
    with open(CONFIG_PATH, encoding="utf-8") as f:
        return yaml.safe_load(f)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/slo")
def slo():
    return load_config()


@app.get("/scenarios")
def scenarios():
    return list_scenarios()


@app.get("/indicator/{scenario_id}")
def indicator(scenario_id: str):
    cfg = load_config()
    try:
        sc = load_scenario(scenario_id.upper())
    except FileNotFoundError:
        raise HTTPException(404, f"Scenario {scenario_id} not found")

    enabled = [k for k, v in cfg["exclusions"].items() if v]
    objective = cfg["slo"]["objective"]
    try:
        ind = compute_indicator(sc["observations"], enabled)
        burn = evaluate_ladder(
            ind["user_visible"]["error_rate"], objective, cfg["ladder"],
            sc["window_minutes"], cfg.get("burn_window_assumption", "sustained"))
    except ValueError as e:
        raise HTTPException(422, str(e))

    budget = budget_status(ind["user_visible"], sc["window_seconds"],
                           objective, cfg["slo"]["window_days"])
    return {"scenario": sc["id"], "title": sc["title"], "window": sc["window"],
            "indicator": ind, "burn": burn, "budget": budget}


@app.get("/attribution/{scenario_id}")
def attribution(scenario_id: str):
    try:
        sc = load_scenario(scenario_id.upper())
    except FileNotFoundError:
        raise HTTPException(404, f"Scenario {scenario_id} not found")
    result = attribute(sc["raw"], RulesReasoning())
    return {"scenario": sc["id"], "title": sc["title"], "reasoning_adapter": "rules", "attribution": result}
