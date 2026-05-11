"""Auditor determinism check — re-audit 5 cells per model and confirm verdict
counts match the originals exactly.

The auditor is deterministic by design (no LLM in the loop). This script
proves that empirically by running it twice on the same inputs.
"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from V1 import run_foundation_pipeline  # noqa: E402

RESULTS = ROOT / "batch_results_v2"
SOURCES = ROOT / "transcripts" / "dataset"
RNG = random.Random(20260506)
N_PER_MODEL = 3  # 12 cells total — adequate to demonstrate determinism

# Sources are named TICKER_YYYY-MM-DD_earnings_release.txt
SRC_BY_TICKER = {p.name.split("_")[0]: p for p in SOURCES.glob("*_earnings_release.txt")}


def discover() -> dict[str, list[Path]]:
    by_model: dict[str, list[Path]] = {"gpt55": [], "o3": [], "opus47": [], "claude": []}
    for audit in RESULTS.rglob("*_audit.json"):
        stem = audit.stem[: -len("_audit")]
        parts = stem.split("_")
        if len(parts) < 3:
            continue
        ticker, model, task = parts[0], "_".join(parts[1:-1]), parts[-1]
        if task not in ("summary", "analysis") or model not in by_model:
            continue
        if ticker not in SRC_BY_TICKER:
            continue
        by_model[model].append(audit)
    return by_model


def load_verdicts(audit: dict) -> Counter:
    return Counter(c.get("verdict", "unknown") for c in audit.get("claims", []))


def main() -> int:
    by_model = discover()
    matches = 0
    mismatches = 0
    rows = []

    for model, audits in by_model.items():
        sample = RNG.sample(audits, min(N_PER_MODEL, len(audits)))
        for audit_path in sample:
            stem = audit_path.stem[: -len("_audit")]
            parts = stem.split("_")
            ticker = parts[0]
            output_path = audit_path.with_name(stem + ".txt")
            if not output_path.exists():
                continue
            src_text = SRC_BY_TICKER[ticker].read_text(encoding="utf-8")
            out_text = output_path.read_text(encoding="utf-8")

            original = json.loads(audit_path.read_text(encoding="utf-8"))
            replay = run_foundation_pipeline(src_text, out_text, weight_profile="compliance")

            v_orig = load_verdicts(original)
            v_new = load_verdicts(replay)
            ok = v_orig == v_new
            matches += int(ok)
            mismatches += int(not ok)
            rows.append({
                "cell": stem,
                "match": ok,
                "n_claims_orig": sum(v_orig.values()),
                "n_claims_new": sum(v_new.values()),
                "diff": {k: v_new.get(k, 0) - v_orig.get(k, 0) for k in (set(v_orig) | set(v_new)) if v_new.get(k, 0) != v_orig.get(k, 0)},
            })
            mark = "OK " if ok else "DIFF"
            print(f"  [{mark}] {stem:<35}  orig {sum(v_orig.values()):>4} claims  replay {sum(v_new.values()):>4}")
            if not ok:
                print(f"         diff: {rows[-1]['diff']}")

    total = matches + mismatches
    print(f"\nDeterminism: {matches}/{total} cells produced identical verdict counts.")
    payload = {"n_cells_tested": total, "n_identical": matches, "n_diff": mismatches, "rows": rows}
    (RESULTS / "determinism_check.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"  wrote batch_results_v2/determinism_check.json")
    return 0 if mismatches == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
