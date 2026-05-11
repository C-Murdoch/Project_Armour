"""Bootstrap 95% CIs + matched 13-ticker subset analysis on v2 batch results.

Outputs:
  batch_results_v2/whitepaper_stats_ci.json
  batch_results_v2/per_model_summary_ci.md      (with CIs)
  batch_results_v2/matched_subset.md             (13-ticker full-coverage cut)
"""
from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from analyze import _row_for, MODEL_LABEL  # noqa: E402

RESULTS = ROOT / "batch_results_v2"
N_BOOT = 5000
RNG = random.Random(20260506)


def load_rows() -> list[dict]:
    rows = []
    for p in sorted(RESULTS.rglob("*_audit.json")):
        r = _row_for(p)
        if r:
            rows.append(r)
    return rows


def bootstrap_rate(num: list[int], denom: list[int], n_boot: int = N_BOOT) -> tuple[float, float, float]:
    """Cluster bootstrap by (cell). Each draw resamples cells with replacement."""
    n = len(num)
    if n == 0 or sum(denom) == 0:
        return (0.0, 0.0, 0.0)
    point = 100.0 * sum(num) / sum(denom)
    samples = []
    idx_range = range(n)
    for _ in range(n_boot):
        idx = [RNG.randrange(n) for _ in idx_range]
        s_num = sum(num[i] for i in idx)
        s_den = sum(denom[i] for i in idx)
        if s_den:
            samples.append(100.0 * s_num / s_den)
    samples.sort()
    lo = samples[int(0.025 * len(samples))]
    hi = samples[int(0.975 * len(samples))]
    return (point, lo, hi)


def aggregate_with_ci(rows: list[dict]) -> dict:
    by_model = defaultdict(list)
    for r in rows:
        by_model[r["model"]].append(r)

    out = []
    for model_key, cells in sorted(by_model.items()):
        ok = [c["ok"] for c in cells]
        fab = [c["fabrication"] for c in cells]
        fail = [c["fail"] for c in cells]
        total = [c["total_claims"] for c in cells]
        acc_p, acc_lo, acc_hi = bootstrap_rate(ok, total)
        fab_p, fab_lo, fab_hi = bootstrap_rate(fab, total)
        fail_p, fail_lo, fail_hi = bootstrap_rate(fail, total)
        out.append({
            "model_key": model_key,
            "model_label": MODEL_LABEL.get(model_key, model_key),
            "n_pairs": len(cells),
            "total_claims": sum(total),
            "accuracy_pct": round(acc_p, 1),
            "accuracy_ci95": [round(acc_lo, 1), round(acc_hi, 1)],
            "fab_rate_pct": round(fab_p, 1),
            "fab_ci95": [round(fab_lo, 1), round(fab_hi, 1)],
            "fail_rate_pct": round(fail_p, 1),
            "fail_ci95": [round(fail_lo, 1), round(fail_hi, 1)],
        })
    # rank by accuracy descending
    out.sort(key=lambda r: -r["accuracy_pct"])
    return out


def matched_subset(rows: list[dict]) -> tuple[list[str], list[dict]]:
    by_ticker_model = defaultdict(set)
    by_ticker_tasks = defaultdict(lambda: defaultdict(set))
    for r in rows:
        by_ticker_model[r["ticker"]].add(r["model"])
        by_ticker_tasks[r["ticker"]][r["model"]].add(r["task"])

    all_models = {"gpt55", "o3", "opus47", "claude"}
    full = sorted(
        t for t, models in by_ticker_model.items()
        if all_models <= models
        and all(len(by_ticker_tasks[t][m]) >= 2 for m in all_models)
    )
    sub_rows = [r for r in rows if r["ticker"] in full]
    return full, sub_rows


def md_table(rows: list[dict], title: str) -> str:
    lines = [
        f"## {title}",
        "",
        "| Model | Pairs | Claims | Accuracy (95% CI) | Fail (95% CI) | Fabrication (95% CI) |",
        "|-------|------:|------:|------------------:|--------------:|---------------------:|",
    ]
    for r in rows:
        lines.append(
            f"| {r['model_label']} | {r['n_pairs']} | {r['total_claims']} | "
            f"**{r['accuracy_pct']}%** ({r['accuracy_ci95'][0]}–{r['accuracy_ci95'][1]}) | "
            f"{r['fail_rate_pct']}% ({r['fail_ci95'][0]}–{r['fail_ci95'][1]}) | "
            f"{r['fab_rate_pct']}% ({r['fab_ci95'][0]}–{r['fab_ci95'][1]}) |"
        )
    return "\n".join(lines) + "\n"


def main() -> int:
    rows = load_rows()
    print(f"Loaded {len(rows)} (model, ticker, task) cells.\n")

    full = aggregate_with_ci(rows)
    full_tickers, sub_rows = matched_subset(rows)
    matched = aggregate_with_ci(sub_rows)

    print(f"Full panel rankings ({len(rows)} cells):")
    for r in full:
        print(f"  {r['model_label']:<22} acc={r['accuracy_pct']}% [{r['accuracy_ci95'][0]}-{r['accuracy_ci95'][1]}]  fab={r['fab_rate_pct']}% [{r['fab_ci95'][0]}-{r['fab_ci95'][1]}]")

    print(f"\nMatched 13-ticker subset ({len(full_tickers)} tickers, {len(sub_rows)} cells):")
    print(f"  Tickers: {', '.join(full_tickers)}")
    for r in matched:
        print(f"  {r['model_label']:<22} acc={r['accuracy_pct']}% [{r['accuracy_ci95'][0]}-{r['accuracy_ci95'][1]}]  fab={r['fab_rate_pct']}% [{r['fab_ci95'][0]}-{r['fab_ci95'][1]}]")

    payload = {
        "n_boot": N_BOOT,
        "seed": 20260506,
        "full_panel": full,
        "matched_subset": {
            "tickers": full_tickers,
            "n_cells": len(sub_rows),
            "per_model": matched,
        },
    }
    (RESULTS / "whitepaper_stats_ci.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")

    md_full = "# Project Armour v2 — Per-model results with bootstrap 95% CIs\n\n"
    md_full += f"_Cluster bootstrap by (model, ticker, task) cell, {N_BOOT} resamples, seed 20260506._\n\n"
    md_full += md_table(full, "Full panel (203 cells)")
    (RESULTS / "per_model_summary_ci.md").write_text(md_full, encoding="utf-8")

    md_match = f"# Matched 13-ticker subset\n\n"
    md_match += f"Tickers with all 4 models × 2 tasks present: **{', '.join(full_tickers)}** ({len(full_tickers)} tickers, {len(sub_rows)} cells).\n\n"
    md_match += md_table(matched, "Matched subset (apples-to-apples)")
    (RESULTS / "matched_subset.md").write_text(md_match, encoding="utf-8")

    print("\nWrote:")
    print("  batch_results_v2/whitepaper_stats_ci.json")
    print("  batch_results_v2/per_model_summary_ci.md")
    print("  batch_results_v2/matched_subset.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
