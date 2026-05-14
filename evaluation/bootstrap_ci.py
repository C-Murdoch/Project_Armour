"""Reproduce Project Armour v0.4 bootstrap confidence intervals.

Resamples the (model, ticker, task) cells with replacement (cluster bootstrap,
5,000 draws, seed 20260506) and verifies the 95% CIs match those stored in
whitepaper_stats_ci.json. Also identifies the balanced 13-ticker matched subset
and reports per-model statistics for that subset.

No API keys, no network calls, no LLM inference required.

Usage:
    python evaluation/bootstrap_ci.py [--results-dir PATH] [--n-boot N] [--no-verify]

Outputs (written to evaluation/outputs/):
    bootstrap_confidence_intervals.csv    full panel per-model CIs
    full_panel_summary.csv                full panel point estimates
    balanced_subset_summary.csv           matched 13-ticker subset
"""
from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from analyze import MODEL_LABEL, _row_for  # noqa: E402

RESULTS = ROOT / "batch_results_v2"
OUT_DIR = ROOT / "evaluation" / "outputs"
DEFAULT_N_BOOT = 5000
DEFAULT_SEED = 20260506


def load_rows(results_dir: Path) -> list[dict]:
    rows = []
    for p in sorted(results_dir.rglob("*_audit.json")):
        r = _row_for(p)
        if r:
            rows.append(r)
    return rows


def bootstrap_rate(
    num: list[int], denom: list[int], rng: random.Random, n_boot: int
) -> tuple[float, float, float]:
    n = len(num)
    if n == 0 or sum(denom) == 0:
        return (0.0, 0.0, 0.0)
    point = 100.0 * sum(num) / sum(denom)
    samples = []
    idx_range = range(n)
    for _ in range(n_boot):
        idx = [rng.randrange(n) for _ in idx_range]
        s_num = sum(num[i] for i in idx)
        s_den = sum(denom[i] for i in idx)
        if s_den:
            samples.append(100.0 * s_num / s_den)
    samples.sort()
    lo = samples[int(0.025 * len(samples))]
    hi = samples[int(0.975 * len(samples))]
    return (point, lo, hi)


def aggregate_with_ci(rows: list[dict], rng: random.Random, n_boot: int) -> list[dict]:
    by_model: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_model[r["model"]].append(r)

    out = []
    for model_key, cells in sorted(by_model.items()):
        ok = [c["ok"] for c in cells]
        fab = [c["fabrication"] for c in cells]
        fail = [c["fail"] for c in cells]
        total = [c["total_claims"] for c in cells]
        acc_p, acc_lo, acc_hi = bootstrap_rate(ok, total, rng, n_boot)
        fab_p, fab_lo, fab_hi = bootstrap_rate(fab, total, rng, n_boot)
        fail_p, fail_lo, fail_hi = bootstrap_rate(fail, total, rng, n_boot)
        out.append({
            "model_key": model_key,
            "model_label": MODEL_LABEL.get(model_key, model_key),
            "n_pairs": len(cells),
            "total_claims": sum(total),
            "accuracy_pct": round(acc_p, 1),
            "accuracy_ci95_lo": round(acc_lo, 1),
            "accuracy_ci95_hi": round(acc_hi, 1),
            "fab_rate_pct": round(fab_p, 1),
            "fab_ci95_lo": round(fab_lo, 1),
            "fab_ci95_hi": round(fab_hi, 1),
            "fail_rate_pct": round(fail_p, 1),
            "fail_ci95_lo": round(fail_lo, 1),
            "fail_ci95_hi": round(fail_hi, 1),
        })
    out.sort(key=lambda r: -r["accuracy_pct"])
    return out


def matched_subset(rows: list[dict]) -> tuple[list[str], list[dict]]:
    """Return tickers where all 4 models have at least 2 tasks, and the matching rows."""
    by_ticker_model: dict[str, set[str]] = defaultdict(set)
    by_ticker_tasks: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    for r in rows:
        by_ticker_model[r["ticker"]].add(r["model"])
        by_ticker_tasks[r["ticker"]][r["model"]].add(r["task"])

    all_models = {"gpt55", "o3", "opus47", "claude"}
    full = sorted(
        t for t, models in by_ticker_model.items()
        if all_models <= models
        and all(len(by_ticker_tasks[t][m]) >= 2 for m in all_models)
    )
    return full, [r for r in rows if r["ticker"] in full]


def write_csv(rows: list[dict], path: Path) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def verify_cis(computed: list[dict], stored_path: Path) -> bool:
    stored = json.loads(stored_path.read_text(encoding="utf-8"))
    stored_by_key = {r["model_key"]: r for r in stored["full_panel"]}

    ok = True
    for row in computed:
        key = row["model_key"]
        if key not in stored_by_key:
            print(f"  WARN  model '{key}' not found in stored artefact")
            continue
        sr = stored_by_key[key]
        for field in ("accuracy_pct", "fab_rate_pct", "fail_rate_pct"):
            if row[field] != sr[field]:
                print(f"  MISMATCH  {key}.{field}: computed={row[field]}, stored={sr[field]}")
                ok = False
        for ci_key, lo_field, hi_field in [
            ("accuracy_ci95", "accuracy_ci95_lo", "accuracy_ci95_hi"),
            ("fab_ci95", "fab_ci95_lo", "fab_ci95_hi"),
            ("fail_ci95", "fail_ci95_lo", "fail_ci95_hi"),
        ]:
            stored_lo, stored_hi = sr[ci_key][0], sr[ci_key][1]
            if row[lo_field] != stored_lo or row[hi_field] != stored_hi:
                print(
                    f"  MISMATCH  {key}.{ci_key}: "
                    f"computed=[{row[lo_field]}, {row[hi_field]}], "
                    f"stored=[{stored_lo}, {stored_hi}]"
                )
                ok = False
    return ok


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--results-dir", default=str(RESULTS),
        help="Path to batch_results_v2/ (default: batch_results_v2/ in repo root).",
    )
    p.add_argument(
        "--n-boot", "--draws", type=int, default=DEFAULT_N_BOOT, dest="n_boot",
        help=f"Bootstrap resamples (default {DEFAULT_N_BOOT}). '--draws N' is an alias.",
    )
    p.add_argument(
        "--seed", type=int, default=DEFAULT_SEED,
        help=f"RNG seed (default {DEFAULT_SEED}).",
    )
    p.add_argument(
        "--no-verify", action="store_true",
        help="Skip comparison against stored whitepaper_stats_ci.json.",
    )
    args = p.parse_args(argv)

    results_dir = Path(args.results_dir)
    if not results_dir.exists():
        print(f"results dir not found: {results_dir}", file=sys.stderr)
        return 1

    rows = load_rows(results_dir)
    full_tickers, sub_rows = matched_subset(rows)

    print("Project Armour v0.4 - bootstrap confidence intervals")
    print("=" * 55)
    print(f"  Results dir    : {results_dir}")
    print(f"  Cells loaded   : {len(rows)}")
    print(f"  Bootstrap draws: {args.n_boot}")
    print(f"  Seed           : {args.seed}")
    print()

    # Use a single RNG across both calls to replicate the original scripts/stats_ci.py draw sequence.
    rng = random.Random(args.seed)
    full_ci = aggregate_with_ci(rows, rng, args.n_boot)
    matched_ci = aggregate_with_ci(sub_rows, rng, args.n_boot)

    print("  Full panel:")
    for r in full_ci:
        print(
            f"    {r['model_label']:<22}  "
            f"acc={r['accuracy_pct']:>5.1f}% "
            f"[{r['accuracy_ci95_lo']}-{r['accuracy_ci95_hi']}]  "
            f"fab={r['fab_rate_pct']:>5.1f}% "
            f"[{r['fab_ci95_lo']}-{r['fab_ci95_hi']}]"
        )

    print()
    print(f"  Matched subset ({len(full_tickers)} tickers, {len(sub_rows)} cells):")
    print(f"  Tickers: {', '.join(full_tickers)}")
    for r in matched_ci:
        print(
            f"    {r['model_label']:<22}  "
            f"acc={r['accuracy_pct']:>5.1f}% "
            f"[{r['accuracy_ci95_lo']}-{r['accuracy_ci95_hi']}]  "
            f"fab={r['fab_rate_pct']:>5.1f}% "
            f"[{r['fab_ci95_lo']}-{r['fab_ci95_hi']}]"
        )

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    write_csv(full_ci, OUT_DIR / "bootstrap_confidence_intervals.csv")
    write_csv(matched_ci, OUT_DIR / "balanced_subset_summary.csv")

    full_summary = [
        {k: v for k, v in r.items() if not k.endswith(("_lo", "_hi"))}
        for r in full_ci
    ]
    write_csv(full_summary, OUT_DIR / "full_panel_summary.csv")

    canonical = args.n_boot == DEFAULT_N_BOOT and args.seed == DEFAULT_SEED
    if not args.no_verify and canonical:
        stored_path = results_dir / "whitepaper_stats_ci.json"
        if stored_path.exists():
            print()
            print("  Verifying against stored whitepaper_stats_ci.json ...")
            ok = verify_cis(full_ci, stored_path)
            if ok:
                print("  PASS  all CIs match stored artefact exactly")
            else:
                print("  FAIL  CI discrepancies found (see above)")
                return 1
        else:
            print(f"  WARN  {stored_path} not found, skipping verification")
    elif not canonical:
        print(f"\n  NOTE  non-canonical parameters (n_boot={args.n_boot}, seed={args.seed}): "
              "verification skipped. Use defaults to verify against stored artefacts.")

    print()
    print("  Outputs written to:")
    for name in (
        "bootstrap_confidence_intervals.csv",
        "full_panel_summary.csv",
        "balanced_subset_summary.csv",
    ):
        print(f"    {OUT_DIR / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
