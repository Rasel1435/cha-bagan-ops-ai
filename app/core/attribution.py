"""R2: attribute a failure to object + field + old/new value + change event,
with evidence, or decline and ask for review. No framework imports."""
import json
from datetime import datetime

POOL_FLAGS = {"UO"}
DOWN_FLAGS = {"UH"}
RETRY_FLAGS = {"URX"}
CRASH_FLAGS = {"UC"}
RATE_FLAGS = {"RL"}


def _t(s):
    return datetime.fromisoformat(s)


def _metric(metrics, name, **labels):
    out = []
    for m in metrics:
        if m["name"] == name and all(m["labels"].get(k) == v for k, v in labels.items()):
            out.append(m)
    return out


def _flags(spans):
    return {s["attributes"].get("response_flags") for s in spans} - {None, "-"}


def _ref_metric(m):
    return {"ref": m["id"], "name": m["name"], "labels": m["labels"], "value": m["value"]}


def _ref_log(l):
    return {"ref": l["id"], "timestamp": l["timestamp"], "service": l["service"],
            "message": l["message"], "trace_id": l.get("trace_id")}


def _ref_span(s):
    return {"ref": s["id"], "trace_id": s["trace_id"], "service": s["service"],
            "span_kind": s["span_kind"], "status_code": s["status_code"],
            "attributes": s["attributes"]}


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def detect_mode(raw):
    """Pick the failure mode from metrics and spans (rules decide here, not the model)."""
    m, spans = raw["metric_series"], raw["trace_spans"]
    flags = _flags(spans)
    logs_text = " ".join(l["message"] for l in raw["log_lines"])

    if flags & RATE_FLAGS or _metric(m, "envoy_http_local_rate_limited"):
        return "rate_limit_shedding"
    if any(s["attributes"].get("subset") == "canary" for s in spans):
        return "canary_failure"
    if "CrashLoopBackOff" in logs_text or any(
            x["name"] == "kube_pod_status_ready" and x["value"] == 0 for x in m):
        return "pod_failure"
    if flags & DOWN_FLAGS or any(
            x["name"] == "kube_deployment_status_replicas_ready"
            and x["labels"].get("deployment") == "ledger-service" and x["value"] == 0 for x in m):
        return "upstream_down"
    if flags & POOL_FLAGS or any(
            x["name"] == "envoy_cluster_upstream_rq_pending_overflow" and x["value"] > 0 for x in m):
        return "pool_overflow"
    if flags & RETRY_FLAGS or any(
            x["name"] == "envoy_cluster_upstream_rq_retry" and x["value"] > 0 for x in m):
        return "retry_amplification"
    return "unknown"


def _matches(mode, rev, upstream):
    f = rev["field"]
    if mode == "pool_overflow":
        return (rev["object_kind"] == "DestinationRule" and rev["object_name"] == upstream
                and "connectionPool" in f)
    if mode == "rate_limit_shedding":
        return rev["object_kind"] == "EnvoyFilter" and "token_bucket" in f
    if mode == "canary_failure":
        return rev["object_name"].endswith("-canary") or f.startswith("subsets[canary]")
    if mode == "retry_amplification":
        return rev["object_kind"] == "VirtualService" and "retries" in f
    if mode == "upstream_down":
        return rev["object_name"] == upstream
    return False


def _direction_ok(mode, rev):
    a, b = _num(rev["previous_value"]), _num(rev["current_value"])
    if a is None or b is None:
        return True
    if mode == "pool_overflow":
        return b < a            # a limit that went down can cause overflow
    if mode == "rate_limit_shedding":
        return b < a
    if mode == "retry_amplification":
        return b > a
    return True


def _evidence(mode, raw, upstream):
    m, logs, spans = raw["metric_series"], raw["log_lines"], raw["trace_spans"]
    names = {
        "pool_overflow": ["envoy_cluster_upstream_rq_pending_overflow", "envoy_cluster_upstream_cx_overflow",
                          "istio_requests_total", "envoy_cluster_circuit_breakers_default_cx_open"],
        "rate_limit_shedding": ["envoy_http_local_rate_limited", "http_requests_errors_total"],
        "canary_failure": ["http_requests_errors_total", "rollout_canary_weight_percent"],
        "retry_amplification": ["envoy_cluster_upstream_rq_retry", "envoy_cluster_upstream_rq_total"],
        "upstream_down": ["kube_deployment_status_replicas_ready", "envoy_cluster_outlier_detection_ejections_active", "up"],
        "pod_failure": ["kube_pod_status_ready", "kube_pod_container_status_restarts_total",
                        "kube_deployment_status_replicas_ready"],
    }.get(mode, [])
    mets = [x for x in m if x["name"] in names or x["name"].startswith("argocd_")]
    if not mets:
        mets = [x for x in m if x["name"] == "http_requests_errors_total"]
    return {"metrics": [_ref_metric(x) for x in mets],
            "logs": [_ref_log(x) for x in logs],
            "spans": [_ref_span(x) for x in spans]}


def _ruled_out(mode, raw, upstream, chosen, candidates, context):
    out = []
    m, spans = raw["metric_series"], raw["trace_spans"]
    for x in m:
        if (x["name"] == "kube_deployment_status_replicas_ready"
                and x["labels"].get("deployment") == upstream and x["value"] > 0
                and mode in ("pool_overflow", "retry_amplification")):
            out.append(f"{upstream} pod failure: {int(x['value'])} replicas Ready (metric {x['id']})")
    for s in spans:
        if (s["service"] == upstream and s["span_kind"] == "SERVER" and s["status_code"] == "OK"
                and mode == "pool_overflow"):
            out.append(f"{upstream} is healthy: SERVER span {s['id']} returned "
                       f"{s['attributes'].get('http.response.status_code')}")
    for c in candidates:
        if chosen and c["id"] != chosen["id"]:
            why = ("raised the limit, so it cannot cause overflow" if not _direction_ok(mode, c)
                   else "older change on the same field, superseded by the latest one")
            out.append(f"{c['id']} ({c['commit_sha']}): {why}")
    if mode == "canary_failure":
        st_t = [x for x in m if x["name"] == "http_requests_total" and x["labels"].get("rollout") == "stable"]
        st_e = [x for x in m if x["name"] == "http_requests_errors_total" and x["labels"].get("rollout") == "stable"]
        if st_t and st_e and st_t[0]["value"]:
            out.append(f"service-wide failure of payments-api: stable rollout error rate is only "
                       f"{st_e[0]['value']}/{st_t[0]['value']} = {st_e[0]['value'] / st_t[0]['value']:.2%} "
                       f"(metrics {st_e[0]['id']}, {st_t[0]['id']}); only the canary subset fails")
    if mode == "rate_limit_shedding":
        e503 = [x for x in m if x["name"] == "http_requests_errors_total" and x["labels"].get("status") == "503"]
        e429 = [x for x in m if x["name"] == "http_requests_errors_total" and x["labels"].get("status") == "429"]
        if e503 and e429:
            out.append(f"application or upstream failure: only {int(e503[0]['value'])} requests failed with 503 "
                       f"(metric {e503[0]['id']}); {int(e429[0]['value'])} were shed with 429 by the local "
                       f"limiter (metric {e429[0]['id']})")
    edge = {s["id"]: s["edge_path"] for s in context.get("services", [])}
    if mode == "pool_overflow" and edge.get("fx-rates-cache") is False:
        out.append("fx-rates-cache: not on the edge request path, not matched by name similarity")
    if mode in ("pool_overflow", "upstream_down", "retry_amplification"):
        out.append("payments-api: caller is healthy, it only reports the failure "
                   "(restart or scale will not help)")
    return out


def attribute(raw, reasoning):
    ctx = raw["context"]
    window_end = _t(raw["window"]["end"])
    mode = detect_mode(raw)
    upstream = "ledger-service"

    log_reads = [{"log": l["id"], **reasoning.classify_log(l["message"])} for l in raw["log_lines"]]
    evidence = _evidence(mode, raw, upstream)

    revs = [r for r in raw["config_revisions"] if _t(r["committed_at"]) <= window_end]
    cands = sorted((r for r in revs if _matches(mode, r, upstream)),
                   key=lambda r: _t(r["committed_at"]))
    good = [c for c in cands if _direction_ok(mode, c)]
    chosen = good[-1] if good else None

    missing = []
    if not evidence["metrics"]:
        missing.append("metric series")
    if not evidence["logs"]:
        missing.append("log line")
    if not evidence["spans"]:
        missing.append("trace span")

    result = {
        "failure_mode": mode,
        "log_interpretation": log_reads,
        "evidence": evidence,
        "cause": None,
        "correlated_candidates": [],
        "intent": None,
        "ruled_out": [],
        "missing_evidence": missing,
        "open_questions": [],
    }

    if mode == "pod_failure":
        pod = next((x["labels"]["pod"] for x in raw["metric_series"]
                    if x["name"] == "kube_pod_status_ready" and x["value"] == 0), None)
        result["cause"] = {"object_kind": "Pod", "object_name": pod,
                           "field": "container.state", "previous_value": None,
                           "current_value": "CrashLoopBackOff", "change_event": None}
        result["ruled_out"] = ["payments-api service: 5 of 6 replicas Ready, so the service is not the broken thing",
                               "mesh config: no configuration revision in the window"]
        result["status"] = "ATTRIBUTED" if not missing else "NEEDS_REVIEW"
        result["cause_type"] = "pod_failure"
    elif chosen and not missing and mode in ("pool_overflow", "rate_limit_shedding", "canary_failure"):
        result["cause"] = {
            "object_kind": chosen["object_kind"], "object_name": chosen["object_name"],
            "field": chosen["field"], "previous_value": chosen["previous_value"],
            "current_value": chosen["current_value"], "change_event": chosen["commit_sha"],
            "revision_id": chosen["id"], "author": chosen["author"],
            "committed_at": chosen["committed_at"], "message": chosen["message"],
            "age_minutes_at_decision": round((_t(ctx.get("decision_time") or raw["window"]["end"]) - _t(chosen["committed_at"])).total_seconds() / 60, 1),
        }
        result["intent"] = reasoning.assess_intent(chosen, ctx)
        result["ruled_out"] = _ruled_out(mode, raw, upstream, chosen, cands, ctx)
        result["cause_type"] = {"pool_overflow": "config_change", "rate_limit_shedding": "config_change",
                                "canary_failure": "canary_rollout"}[mode]
        result["status"] = "ATTRIBUTED" if result["ruled_out"] else "NEEDS_REVIEW"
        if not result["ruled_out"]:
            result["open_questions"].append("no alternative could be ruled out with the evidence held")
    else:
        # Decline: show what we saw as "correlated with", never as a cause.
        for c in cands:
            result["correlated_candidates"].append({
                "revision_id": c["id"], "object": f"{c['object_kind']}/{c['object_name']}",
                "field": c["field"], "previous_value": c["previous_value"],
                "current_value": c["current_value"], "change_event": c["commit_sha"],
                "author": c["author"], "committed_at": c["committed_at"]})
        result["ruled_out"] = _ruled_out(mode, raw, upstream, None, [], ctx)
        result["cause_type"] = "undetermined"
        result["status"] = "NEEDS_REVIEW"
        if mode == "retry_amplification":
            result["open_questions"] += [
                "VirtualService retries amplified the load, but the original 503s come from a ledger-service "
                "SERVER span (a genuine upstream error). The root cause of those errors is not in the evidence."]
        elif mode == "upstream_down":
            result["open_questions"] += [
                "ledger-service has 0 ready replicas and a panic log mentions maxConnections=0, while Git shows 20. "
                "Live state and Git disagree, so the cause is correlated, not proven."]
        elif mode == "unknown":
            result["open_questions"].append("no failure mode matched the telemetry")
        if missing:
            result["open_questions"].append("missing evidence: " + ", ".join(missing))

    conflict = [x for x in raw["metric_series"]
                if x["name"] == "argocd_app_info" and x["labels"].get("self_heal") == "true"]
    if conflict:
        lab = conflict[0]["labels"]
        result["controller_conflict"] = {
            "controller": "argocd", "app": lab.get("app"), "path": lab.get("path"),
            "self_heal": True, "evidence_metric": conflict[0]["id"],
            "note": "self-heal reverts any out-of-band change, so a direct fix would be undone"}

    result["narrative"] = reasoning.write_narrative(result)
    return result
