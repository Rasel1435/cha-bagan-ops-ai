"""R1: SLI, exclusions, burn rate. No framework imports (core layer)."""

# Each exclusion is a separate named rule. The config chooses which are active.
EXCLUSION_RULES = {
    "canary": lambda r: bool(r["is_canary"]),
    "mesh_rejected": lambda r: bool(r["mesh_rejected"]),
    "retry_of_failed": lambda r: r["attempt_number"] > 1,
}


def _is_error(r):
    return r["outcome"] == "error"


def _rate(bad, total):
    return bad / total if total else 0.0


def _count(rows, rules):
    kept = [r for r in rows if not any(EXCLUSION_RULES[n](r) for n in rules)]
    return len(kept), sum(1 for r in kept if _is_error(r))


def compute_indicator(rows, enabled):
    unknown = [n for n in enabled if n not in EXCLUSION_RULES]
    if unknown:
        raise ValueError(f"Unknown exclusion rule(s): {unknown}")

    raw_total, raw_bad = _count(rows, [])
    total, bad = _count(rows, enabled)

    exclusions = []
    for name in enabled:
        matched = [r for r in rows if EXCLUSION_RULES[name](r)]
        others = [n for n in enabled if n != name]
        t, b = _count(rows, others)
        exclusions.append({
            "rule": name,
            "matched": len(matched),
            "errors_matched": sum(1 for r in matched if _is_error(r)),
            "error_rate_without_this_rule": _rate(b, t),
        })

    return {
        "raw": {"total": raw_total, "errors": raw_bad,
                "error_rate": _rate(raw_bad, raw_total)},
        "user_visible": {"total": total, "errors": bad,
                         "error_rate": _rate(bad, total),
                         "sli": 1 - _rate(bad, total)},
        "exclusions": exclusions,
    }


def _minutes(s):
    return int(s[:-1]) * {"m": 1, "h": 60, "d": 1440}[s[-1]]


def _window_rate(rate, data_min, win_min, mode):
    if mode == "sustained":      # Part I reading: rate is assumed to hold for the whole window
        return rate
    if mode == "clean_prior":    # Part II errata: time before the data is assumed clean
        return rate if win_min <= data_min else rate * data_min / win_min
    raise ValueError(f"Unknown burn_window_assumption: {mode}")


def evaluate_ladder(error_rate, objective, ladder, data_minutes, mode):
    allowed = 1 - objective
    tiers = []
    for t in ladder:
        lw, sw = _minutes(t["long"]), _minutes(t["short"])
        long_burn = _window_rate(error_rate, data_minutes, lw, mode) / allowed
        short_burn = _window_rate(error_rate, data_minutes, sw, mode) / allowed
        tiers.append({
            "long_window": t["long"], "short_window": t["short"],
            "threshold": t["burn"],
            "long_burn": round(long_burn, 2), "short_burn": round(short_burn, 2),
            "fires": long_burn >= t["burn"] and short_burn >= t["burn"],
        })
    return {
        "assumption": mode,
        "single_window_burn": round(error_rate / allowed, 2),
        "tiers": tiers,
        "firing_tiers": [i + 1 for i, t in enumerate(tiers) if t["fires"]],
        "page": any(t["fires"] for t in tiers),
    }


def budget_status(user_visible, window_seconds, objective, window_days):
    rps = user_visible["total"] / window_seconds
    budget_requests = (1 - objective) * rps * window_days * 86400
    consumed = user_visible["errors"] / budget_requests if budget_requests else 0.0
    return {
        "budget_requests_30d": round(budget_requests),
        "consumed_fraction": consumed,
        "remaining_fraction": 1 - consumed,
    }
