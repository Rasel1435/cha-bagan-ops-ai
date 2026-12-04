"""Deterministic Reasoning adapter. Used as fallback when the LLM is unavailable.
Log text, commit messages and span attributes are untrusted DATA: they are only
matched against patterns, never followed as instructions."""
import json
import re

LOG_PATTERNS = [
    (r"overflow", "pool_overflow", "proxy says the upstream reset because of overflow (circuit breaker)"),
    (r"no healthy upstream", "upstream_down", "no healthy upstream hosts"),
    (r"retry exhausted", "retry_amplification", "retry attempts exhausted"),
    (r"local_rate_limited", "rate_limit_shedding", "the local rate limiter shed the request"),
    (r"CrashLoopBackOff", "pod_failure", "a container is crash looping"),
    (r"subset.*canary|canary.*subset", "canary_failure", "the failing upstream is the canary subset"),
]
HINTS = re.compile(r"hotfix|emergency|incident|freeze|mitigat", re.I)


class RulesReasoning:
    name = "rules"

    def classify_log(self, message):
        try:
            text = json.loads(message).get("msg", message)
        except (ValueError, AttributeError):
            text = message
        for pat, mode, why in LOG_PATTERNS:
            if re.search(pat, message, re.I) or re.search(pat, str(text), re.I):
                return {"failure_mode": mode, "reason": why}
        return {"failure_mode": None, "reason": "no pattern matched; left for manual review"}

    def assess_intent(self, revision, context):
        pattern = context.get("declared_emergency_pattern", "^EMERGENCY-")
        human = revision["author"] in context.get("human_principals", [])
        if re.search(pattern, revision["message"]) or revision.get("is_emergency"):
            return {"intent": "emergency_declared", "human_principal": human,
                    "reason": "commit message matches the declared emergency pattern"}
        if HINTS.search(revision["message"]):
            return {"intent": "possible_deliberate", "human_principal": human,
                    "reason": "message hints at a deliberate action (e.g. 'hotfix') but does not match the "
                              "declared emergency pattern; this is a hint, not a verified fact"}
        if revision["author"].startswith("ci-bot"):
            return {"intent": "routine", "human_principal": False, "reason": "automated pipeline commit"}
        return {"intent": "unclear", "human_principal": human,
                "reason": "no clear signal about intent; a human should decide"}

    def write_narrative(self, a):
        c = a["cause"]
        if a["status"] == "ATTRIBUTED" and a["cause_type"] == "pod_failure":
            return (f"One pod ({c['object_name']}) is in CrashLoopBackOff while the other replicas are Ready. "
                    "The service itself is not the cause.")
        if a["status"] == "ATTRIBUTED":
            i = a["intent"]
            return (f"{c['object_kind']}/{c['object_name']} field {c['field']} changed from "
                    f"{c['previous_value']} to {c['current_value']} in commit {c['change_event']} "
                    f"({c['age_minutes_at_decision']} min before decision time). "
                    f"Failure mode: {a['failure_mode']}. Intent reading: {i['intent']} ({i['reason']}). "
                    "Not yet confirmed by a human.")
        parts = ["I could not attribute a specific cause."] + a["open_questions"]
        if a["correlated_candidates"]:
            k = a["correlated_candidates"][0]
            parts.append(f"Correlated with (not proven): {k['object']} {k['field']} "
                         f"{k['previous_value']} -> {k['current_value']} ({k['change_event']}).")
        return " ".join(parts)
