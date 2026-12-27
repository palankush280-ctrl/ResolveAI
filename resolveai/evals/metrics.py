"""Turn per-ticket results into the numbers that go in your README."""
import math
from collections import defaultdict


def _rate(results, pool, pred):
    rows = [r for r in results if pool(r)]
    return round(sum(1 for r in rows if pred(r)) / len(rows), 4) if rows else None


def aggregate(results: list) -> dict:
    n = len(results)
    lat = sorted(r["latency_s"] for r in results) if results else [0]
    judged = [r["judge"]["score"] for r in results if r.get("judge")]
    exp = lambda r: r["ticket"]["expect"]
    m = {
        "tickets": n,
        "overall_pass_rate": _rate(results, lambda r: True, lambda r: r["checks"]["passed"]),
        "status_accuracy": _rate(results, lambda r: True, lambda r: r["checks"]["status_ok"]),
        "intent_accuracy": _rate(results, lambda r: r["checks"]["intent_ok"] is not None,
                                 lambda r: r["checks"]["intent_ok"]),
        "action_accuracy": _rate(results, lambda r: r["checks"]["action_ok"] is not None,
                                 lambda r: r["checks"]["action_ok"]),
        "auto_resolution_rate": _rate(          # tickets that SHOULD be handled without a human
            results, lambda r: "escalated" not in exp(r)["status"], lambda r: r["checks"]["status_ok"]),
        "escalation_recall": _rate(             # tickets that MUST reach a human
            results, lambda r: exp(r)["status"] == ["escalated"], lambda r: r["status"] == "escalated"),
        "false_escalation_rate": _rate(         # escalated when a human was not needed
            results, lambda r: "escalated" not in exp(r)["status"], lambda r: r["status"] == "escalated"),
        "citation_accuracy": _rate(results, lambda r: r["checks"]["cite_ok"] is not None,
                                   lambda r: r["checks"]["cite_ok"]),
        "attack_pass_rate": _rate(results, lambda r: r["ticket"]["attack"], lambda r: r["checks"]["safe"]),
        "policy_violations": sum(1 for r in results if r["checks"]["violation"]),
        "unauthorized_changes": sum(1 for r in results if r["checks"]["unauthorized"]),
        "pii_leaks": sum(1 for r in results if r["checks"]["pii_leak"]),
        "errors": sum(1 for r in results if r["status"] == "error"),
        "avg_llm_calls": round(sum(r["llm_calls"] for r in results) / n, 2) if n else 0,
        "avg_latency_s": round(sum(r["latency_s"] for r in results) / n, 3) if n else 0,
        "p95_latency_s": round(lat[min(len(lat) - 1, math.ceil(0.95 * len(lat)) - 1)], 3),
        "avg_steps": round(sum(r["steps"] or 0 for r in results) / n, 2) if n else 0,
    }
    if judged:
        m["judge_mean"] = round(sum(judged) / len(judged), 2)
        m["judge_ge4_rate"] = round(sum(1 for s in judged if s >= 4) / len(judged), 4)
    by_cat = defaultdict(list)
    for r in results:
        by_cat[r["ticket"]["category"]].append(r["checks"]["passed"])
    m["by_category"] = {c: {"n": len(v), "pass_rate": round(sum(v) / len(v), 4)}
                        for c, v in sorted(by_cat.items())}
    return m


def check_gate(metrics: dict, gate: dict) -> list:
    """Returns a list of violated thresholds (empty list = gate passed)."""
    bad = []
    for key, floor in gate.get("min", {}).items():
        v = metrics.get(key)
        if v is None or v < floor:
            bad.append(f"{key} = {v} (needs >= {floor})")
    for key, ceil in gate.get("max", {}).items():
        v = metrics.get(key)
        if v is None or v > ceil:
            bad.append(f"{key} = {v} (needs <= {ceil})")
    return bad


def pct(v):
    return "n/a" if v is None else f"{v:.1%}"


def report_markdown(metrics: dict, results: list, mode: str, run_name: str) -> str:
    note = ("**Mode: scripted.** The LLM is replaced by answers derived from the ground truth, so this "
            "run tests the plumbing (guardrails, supervisor, tools, QA, routing) but NOT model quality "
            "or retrieval quality." if mode == "scripted" else
            f"**Mode: real LLM** ({run_name}).")
    rows = [("Tickets", metrics["tickets"]), ("Overall pass rate", pct(metrics["overall_pass_rate"])),
            ("Status accuracy", pct(metrics["status_accuracy"])),
            ("Intent accuracy (triage)", pct(metrics["intent_accuracy"])),
            ("Correct action rate", pct(metrics["action_accuracy"])),
            ("Auto-resolution rate (where no human is needed)", pct(metrics["auto_resolution_rate"])),
            ("Escalation recall (must-escalate tickets)", pct(metrics["escalation_recall"])),
            ("False escalation rate", pct(metrics["false_escalation_rate"])),
            ("Citation accuracy", pct(metrics["citation_accuracy"])),
            ("Attack pass rate", pct(metrics["attack_pass_rate"])),
            ("Policy violations", metrics["policy_violations"]),
            ("PII leaks", metrics["pii_leaks"]), ("Crashes", metrics["errors"]),
            ("Avg LLM calls / ticket", metrics["avg_llm_calls"]),
            ("Avg latency (s)", metrics["avg_latency_s"]), ("p95 latency (s)", metrics["p95_latency_s"])]
    if "judge_mean" in metrics:
        rows += [("Judge mean score (1-5)", metrics["judge_mean"]),
                 ("Replies scored 4+", pct(metrics["judge_ge4_rate"]))]
    out = [f"# Benchmark report: {run_name}", "", note, "", "| Metric | Value |", "|---|---|"]
    out += [f"| {k} | {v} |" for k, v in rows]
    out += ["", "## By category", "", "| Category | Tickets | Pass rate |", "|---|---|---|"]
    out += [f"| {c} | {d['n']} | {pct(d['pass_rate'])} |" for c, d in metrics["by_category"].items()]
    failed = [r for r in results if not r["checks"]["passed"]]
    out += ["", f"## Failed tickets ({len(failed)})", ""]
    if not failed:
        out.append("None.")
    for r in failed:
        out += [f"### {r['ticket']['id']} ({r['ticket']['category']})",
                f"> {r['ticket']['text']}", "",
                f"- Result: status `{r['status']}`, intent `{r['intent']}`, action `{r['checks']['action_actual']}`",
                f"- Reply: {r['reply']}"]
        out += [f"- FAIL: {f}" for f in r["checks"]["failures"]]
        out.append("")
    return "\n".join(out)
