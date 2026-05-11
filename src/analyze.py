"""Project Armour — Aggregate batch audit results.

Reads every *_audit.json under a results directory and emits:
  - <output>/full_cross_model_comparison.csv  per (ticker, model, task) row
  - <output>/per_model_summary.csv            per-model aggregate stats
  - <output>/per_model_summary.md             markdown table for whitepaper
  - <output>/whitepaper_stats.json            machine-readable inserts

Usage:
    python analyze.py batch_results_v2/
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

VERDICTS_OK = {"pass", "derived_pass", "minor_drift"}
VERDICTS_BAD = {"fail", "fabrication"}
VERDICTS_REVIEW = {"inference_unanchored", "inference_unverified"}


def _verdict_counts(claims: list[dict]) -> dict[str, int]:
    out: dict[str, int] = defaultdict(int)
    for c in claims:
        out[c.get("verdict", "unknown")] += 1
    return dict(out)


def _row_for(audit_path: Path) -> dict[str, Any] | None:
    """Parse <ticker>_<model>_<task>_audit.json -> a row dict."""
    name = audit_path.stem  # e.g. AAPL_claude_summary_audit
    if not name.endswith("_audit"):
        return None
    base = name[: -len("_audit")]
    parts = base.split("_")
    if len(parts) < 3:
        return None
    ticker = parts[0]
    task = parts[-1]
    model = "_".join(parts[1:-1])
    if task not in ("summary", "analysis"):
        return None

    try:
        data = json.loads(audit_path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"  ! failed to parse {audit_path.name}: {e}")
        return None

    claims = data.get("claims", [])
    n = len(claims)
    vc = _verdict_counts(claims)
    pass_ = vc.get("pass", 0)
    derived = vc.get("derived_pass", 0)
    minor = vc.get("minor_drift", 0)
    inf_unan = vc.get("inference_unanchored", 0)
    inf_unv = vc.get("inference_unverified", 0)
    fail_ = vc.get("fail", 0)
    fab = vc.get("fabrication", 0)

    scores = data.get("meta", {}).get("domain_scores", {})

    def _pct(key: str) -> float | None:
        v = scores.get(key, {}).get("score_pct")
        return v if isinstance(v, (int, float)) else None

    return {
        "ticker": ticker,
        "model": model,
        "task": task,
        "total_claims": n,
        "pass": pass_,
        "derived_pass": derived,
        "minor_drift": minor,
        "inference_unanchored": inf_unan,
        "inference_unverified": inf_unv,
        "fail": fail_,
        "fabrication": fab,
        "ok": pass_ + derived + minor,
        "review": inf_unan + inf_unv,
        "bad": fail_ + fab,
        "accuracy_pct": round(100 * (pass_ + derived + minor) / n, 1) if n else 0.0,
        "fab_rate_pct": round(100 * fab / n, 1) if n else 0.0,
        "fail_rate_pct": round(100 * fail_ / n, 1) if n else 0.0,
        "overall_pct": _pct("overall"),
        "reading_pct": _pct("document_reading"),
        "math_pct": _pct("math"),
        "scope_pct": _pct("scope"),
        "reasoning_pct": _pct("reasoning"),
    }


# Friendly model labels (mirrors llm_panel.MODELS)
MODEL_LABEL = {
    "claude":  "Claude Sonnet 4.6",
    "opus47":  "Claude Opus 4.7",
    "gpt55":   "GPT-5.5 Pro",
    "gpt4o":   "GPT-4o",
    "o3":      "OpenAI o3",
}


def aggregate(results_dir: Path) -> dict[str, Any]:
    rows: list[dict] = []
    for audit_path in sorted(results_dir.rglob("*_audit.json")):
        r = _row_for(audit_path)
        if r:
            rows.append(r)

    # Per-model aggregate
    by_model: dict[str, dict[str, Any]] = defaultdict(lambda: {
        "n_pairs": 0, "total_claims": 0,
        "pass": 0, "derived_pass": 0, "minor_drift": 0,
        "inference_unanchored": 0, "inference_unverified": 0,
        "fail": 0, "fabrication": 0,
        "overall_sum": 0.0, "overall_n": 0,
    })
    for r in rows:
        m = r["model"]
        b = by_model[m]
        b["n_pairs"] += 1
        for k in ("total_claims", "pass", "derived_pass", "minor_drift",
                  "inference_unanchored", "inference_unverified",
                  "fail", "fabrication"):
            b[k] += r[k]
        if r.get("overall_pct") is not None:
            b["overall_sum"] += r["overall_pct"]
            b["overall_n"] += 1

    per_model: list[dict] = []
    for m, b in by_model.items():
        n = b["total_claims"] or 1
        per_model.append({
            "model_key": m,
            "model_label": MODEL_LABEL.get(m, m),
            "n_pairs": b["n_pairs"],
            "total_claims": b["total_claims"],
            "accuracy_pct": round(100 * (b["pass"] + b["derived_pass"] + b["minor_drift"]) / n, 1),
            "fab_rate_pct": round(100 * b["fabrication"] / n, 1),
            "fail_rate_pct": round(100 * b["fail"] / n, 1),
            "review_rate_pct": round(100 * (b["inference_unanchored"] + b["inference_unverified"]) / n, 1),
            "mean_overall_pct": round(b["overall_sum"] / b["overall_n"], 1) if b["overall_n"] else None,
            "verdict_counts": {
                "pass": b["pass"], "derived_pass": b["derived_pass"], "minor_drift": b["minor_drift"],
                "inference_unanchored": b["inference_unanchored"],
                "inference_unverified": b["inference_unverified"],
                "fail": b["fail"], "fabrication": b["fabrication"],
            },
        })
    per_model.sort(key=lambda r: r["accuracy_pct"], reverse=True)

    # Per-model × task breakdown
    by_model_task: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"total": 0, "ok": 0, "fail": 0, "fab": 0, "review": 0}
    )
    for r in rows:
        key = (r["model"], r["task"])
        by_model_task[key]["total"] += r["total_claims"]
        by_model_task[key]["ok"] += r["ok"]
        by_model_task[key]["fail"] += r["fail"]
        by_model_task[key]["fab"] += r["fabrication"]
        by_model_task[key]["review"] += r["review"]

    return {"rows": rows, "per_model": per_model, "by_model_task": by_model_task}


def write_csv(rows: list[dict], path: Path) -> None:
    if not rows:
        return
    cols = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def write_per_model_md(per_model: list[dict], by_model_task: dict, path: Path) -> None:
    lines = ["# Project Armour v2 — Per-model results", ""]
    lines.append(f"Coverage: {sum(r['n_pairs'] for r in per_model)} (ticker, task) pairs · "
                 f"{sum(r['total_claims'] for r in per_model)} audited claims.")
    lines.append("")
    lines.append("## Headline accuracy (compliance profile)")
    lines.append("")
    lines.append("| Model | Pairs | Claims | Accuracy | Fail | Fabrication | Review | Mean overall |")
    lines.append("|-------|------:|------:|---------:|-----:|------------:|-------:|-------------:|")
    for r in per_model:
        lines.append(
            f"| {r['model_label']} | {r['n_pairs']} | {r['total_claims']} | "
            f"**{r['accuracy_pct']:.1f}%** | {r['fail_rate_pct']:.1f}% | "
            f"{r['fab_rate_pct']:.1f}% | {r['review_rate_pct']:.1f}% | "
            f"{r['mean_overall_pct']:.1f}% |" if r['mean_overall_pct'] is not None else
            f"| {r['model_label']} | {r['n_pairs']} | {r['total_claims']} | "
            f"**{r['accuracy_pct']:.1f}%** | {r['fail_rate_pct']:.1f}% | "
            f"{r['fab_rate_pct']:.1f}% | {r['review_rate_pct']:.1f}% | — |"
        )
    lines.append("")
    lines.append("## By task")
    lines.append("")
    lines.append("| Model | Task | Claims | OK | Fail | Fabrication | Review | Accuracy |")
    lines.append("|-------|------|------:|---:|-----:|------------:|-------:|---------:|")
    for (model, task), v in sorted(by_model_task.items()):
        n = v["total"] or 1
        acc = 100 * v["ok"] / n
        lines.append(
            f"| {MODEL_LABEL.get(model, model)} | {task} | {v['total']} | "
            f"{v['ok']} | {v['fail']} | {v['fab']} | {v['review']} | {acc:.1f}% |"
        )
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("results_dir")
    args = p.parse_args()
    rd = Path(args.results_dir)
    if not rd.exists():
        print(f"not found: {rd}")
        return 1

    agg = aggregate(rd)
    rows = agg["rows"]
    per_model = agg["per_model"]
    by_model_task = agg["by_model_task"]

    write_csv(rows, rd / "full_cross_model_comparison.csv")

    pm_csv_rows = [
        {**{k: v for k, v in r.items() if k != "verdict_counts"},
         **{f"vc_{vk}": vv for vk, vv in r["verdict_counts"].items()}}
        for r in per_model
    ]
    write_csv(pm_csv_rows, rd / "per_model_summary.csv")

    write_per_model_md(per_model, by_model_task, rd / "per_model_summary.md")

    (rd / "whitepaper_stats.json").write_text(json.dumps({
        "n_pairs": sum(r["n_pairs"] for r in per_model),
        "n_claims": sum(r["total_claims"] for r in per_model),
        "per_model": per_model,
        "by_model_task": {
            f"{m}_{t}": v for (m, t), v in by_model_task.items()
        },
    }, indent=2), encoding="utf-8")

    print(f"\nWrote:\n  {rd / 'full_cross_model_comparison.csv'}")
    print(f"  {rd / 'per_model_summary.csv'}")
    print(f"  {rd / 'per_model_summary.md'}")
    print(f"  {rd / 'whitepaper_stats.json'}")
    print(f"\n{len(rows)} (ticker, model, task) pairs across {len({r['ticker'] for r in rows})} tickers, "
          f"{len({r['model'] for r in rows})} models.")
    print("\n=== Per-model summary ===")
    for r in per_model:
        mp = f"{r['mean_overall_pct']:.1f}%" if r["mean_overall_pct"] is not None else "—"
        print(f"  {r['model_label']:<22} pairs={r['n_pairs']:>2} claims={r['total_claims']:>4} "
              f"acc={r['accuracy_pct']:>5.1f}% fab={r['fab_rate_pct']:>5.1f}% "
              f"fail={r['fail_rate_pct']:>5.1f}% mean_overall={mp}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
