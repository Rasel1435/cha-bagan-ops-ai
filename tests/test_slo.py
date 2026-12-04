from app.core.slo import compute_indicator


def row(outcome="success", canary=False, rejected=False, attempt=1):
    return {"outcome": outcome, "is_canary": canary,
            "mesh_rejected": rejected, "attempt_number": attempt}


def test_exclusions_are_applied_and_counted():
    rows = ([row("error", canary=True)] * 20 + [row("error")] * 4
            + [row()] * 76 + [row("error", attempt=2)] * 5)
    rules = ["canary", "mesh_rejected", "retry_of_failed"]
    ind = compute_indicator(rows, rules)

    assert ind["raw"]["errors"] == 29
    assert ind["user_visible"]["total"] == 80
    assert ind["user_visible"]["errors"] == 4
    by_rule = {e["rule"]: e for e in ind["exclusions"]}
    assert by_rule["canary"]["matched"] == 20
    assert by_rule["retry_of_failed"]["matched"] == 5
    assert by_rule["canary"]["error_rate_without_this_rule"] == 0.24
