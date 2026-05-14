"""Reproduce Project Armour v0.4 headline statistics from committed audit artefacts.

Reads every *_audit.json in batch_results_v2/, recomputes per-model aggregate
statistics from the raw claim verdicts, and verifies the results match the
stored whitepaper_stats.json exactly.

No API keys, no network calls, no LLM inference required.

Usage:
    python evaluation/reproduce_v04.py [--results-dir PATH] [--no-verify]

Outputs (written to evaluation/outputs/):
    full_panel_claims.csv         per-(ticker, model, task) row
    headline_model_summary.csv    per-model aggregate stats
    headline_model_summary.md     markdown table
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from analyze import MODEL_LABEL, aggregate  # noqa: E402

RESULTS = ROOT / "batch_results_v2"
OUT_DIR = ROOT / "evaluation" / "outputs"


def write_csv(rows: list[dict], path: Path) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    cols = list(rows[0].keys())
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)


def verify_against_stored(per_model: list[dict], stored_path: Path) -> bool:
    stored = json.loads(stored_path.read_text(encoding="utf-8"))
    stored_by_key = {r["model_key"]: r for r in stored["per_model"]}
    computed_n_claims = sum(r["total_claims"] for r in per_model)
    computed_n_pairs = sum(r["n_pairs"] for r in per_model)

    ok = True
    if computed_n_claims != stored["n_claims"]:
        print(f"  MISMATCH  n_claims: computed={computed_n_claims}, stored={stored['n_claims']}")
        ok = False
    if computed_n_pairs != stored["n_pairs"]:
        print(f"  MISMATCH  n_pairs: computed={computed_n_pairs}, stored={stored['n_pairs']}")
        ok = False

    for r in per_model:
        key = r["model_key"]
        if key not in stored_by_key:
            print(f"  WARN  model '{key}' not found in stored artefact")
            continue
        sr = stored_by_key[key]
        for field in ("n_pairs", "total_claims", "accuracy_pct", "fab_rate_pct", "fail_rate_pct"):
            if r[field] != sr[field]:
                print(f"  MISMATCH  {key}.{field}: computed={r[field]}, stored={sr[field]}")
                ok = False
    return ok


def build_md(per_model: list[dict], n_pairs: int, n_claims: int, n_cells: int) -> str:
    lines = [
        "# Project Armour v0.4 - Headline model statistics",
        "",
        f"Reproduced from {n_cells} committed audit artefacts "
        f"({n_pairs} ticker-model-task pairs, {n_claims} claims).",
        "",
        "Metric definitions: accuracy = (pass + derived_pass + minor_drift) / total.",
        "Fabrication = claims with no traceable anchor in the source document.",
        "",
        "| Model | Pairs | Claims | Accuracy | Fabrication | Fail |",
        "|-------|------:|------:|---------:|------------:|-----:|",
    ]
    for r in per_model:
        lines.append(
            f"| {r['model_label']} | {r['n_pairs']} | {r['total_claims']} | "
            f"**{r['accuracy_pct']}%** | {r['fab_rate_pct']}% | {r['fail_rate_pct']}% |"
        )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--results-dir", default=str(RESULTS),
        help="Path to batch_results_v2/ (default: batch_results_v2/ in repo root).",
    )
    p.add_argument(
        "--no-verify", action="store_true",
        help="Skip comparison against stored whitepaper_stats.json.",
    )
    args = p.parse_args(argv)

    results_dir = Path(args.results_dir)
    if not results_dir.exists():
        print(f"results dir not found: {results_dir}", file=sys.stderr)
        return 1

    agg = aggregate(results_dir)
    rows = agg["rows"]
    per_model = agg["per_model"]

    n_claims = sum(r["total_claims"] for r in per_model)
    n_pairs = sum(r["n_pairs"] for r in per_model)
    n_tickers = len({r["ticker"] for r in rows})

    print("Project Armour v0.4 - headline statistics reproduction")
    print("=" * 55)
    print(f"  Results dir : {results_dir}")
    print(f"  Audit cells : {len(rows)} (ticker x model x task)")
    print(f"  Tickers     : {n_tickers}")
    print(f"  Models      : {len({r['model'] for r in rows})}")
    print(f"  Total pairs : {n_pairs}")
    print(f"  Total claims: {n_claims}")
    print()
    print("  Per-model breakdown:")
    for r in per_model:
        print(
            f"    {r['model_label']:<22}  pairs={r['n_pairs']:>2}  "
            f"claims={r['total_claims']:>4}  "
            f"acc={r['accuracy_pct']:>5.1f}%  "
            f"fab={r['fab_rate_pct']:>5.1f}%"
        )

    OUT_DIR.mkdir(parents=True, exist_ok=True)

    write_csv(rows, OUT_DIR / "full_panel_claims.csv")

    pm_csv_rows = [
        {
            **{k: v for k, v in r.items() if k != "verdict_counts"},
            **{f"vc_{vk}": vv for vk, vv in r["verdict_counts"].items()},
        }
        for r in per_model
    ]
    write_csv(pm_csv_rows, OUT_DIR / "headline_model_summary.csv")

    (OUT_DIR / "headline_model_summary.md").write_text(
        build_md(per_model, n_pairs, n_claims, len(rows)),
        encoding="utf-8",
    )

    if not args.no_verify:
        stored_path = results_dir / "whitepaper_stats.json"
        if stored_path.exists():
            print()
            print("  Verifying against stored whitepaper_stats.json ...")
            ok = verify_against_stored(per_model, stored_path)
            if ok:
                print(f"  PASS  all headline numbers match stored artefact exactly")
            else:
                print("  FAIL  discrepancies found (see above)")
                return 1
        else:
            print(f"  WARN  {stored_path} not found, skipping verification")

    print()
    print("  Outputs written to:")
    for name in ("full_panel_claims.csv", "headline_model_summary.csv", "headline_model_summary.md"):
        print(f"    {OUT_DIR / name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
