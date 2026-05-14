# Evaluation reproducibility

This directory contains scripts that reproduce the v0.4 headline numbers from
committed artefacts, without regenerating any LLM outputs and without calling
any external service.

---

## Prerequisites

```bash
pip install -e .
```

No API keys required. All inputs are committed files in `batch_results_v2/`.

---

## Scripts

### `reproduce_v04.py`

Reads every `*_audit.json` in `batch_results_v2/`, recomputes per-model
aggregate statistics from the raw claim verdicts, and verifies the results
match `batch_results_v2/whitepaper_stats.json` exactly.

```bash
python evaluation/reproduce_v04.py
```

Expected output (last lines):

```
  PASS  all headline numbers match stored artefact exactly
```

Optional flags:

- `--results-dir PATH` - use a different results directory
- `--no-verify` - skip comparison against stored artefact

### `bootstrap_ci.py`

Runs the cluster bootstrap (5,000 draws, seed 20260506, clustered at
(model, ticker, task) cell level) over the full panel and the balanced
13-ticker matched subset. Verifies the 95% confidence intervals match
`batch_results_v2/whitepaper_stats_ci.json` exactly.

```bash
python evaluation/bootstrap_ci.py
```

Expected output (last lines):

```
  PASS  all CIs match stored artefact exactly
```

Optional flags:

- `--n-boot N` - number of bootstrap resamples (default 5000)
- `--seed N` - RNG seed (default 20260506)
- `--no-verify` - skip comparison against stored artefact

---

## Outputs

Both scripts write to `evaluation/outputs/`.

| File | Description |
|------|-------------|
| `full_panel_claims.csv` | Per-(ticker, model, task) row with all verdict counts |
| `headline_model_summary.csv` | Per-model aggregate statistics |
| `headline_model_summary.md` | Markdown table for the headline results |
| `bootstrap_confidence_intervals.csv` | Full panel per-model CIs |
| `full_panel_summary.csv` | Full panel point estimates (no CIs) |
| `balanced_subset_summary.csv` | Matched 13-ticker subset per-model CIs |

---

## Metric definitions

| Metric | Definition |
|--------|-----------|
| **Accuracy** | (pass + derived_pass + minor_drift) / total claims |
| **Fabrication rate** | fabrication / total claims |
| **Fail rate** | fail / total claims |
| **Review rate** | (inference_unanchored + inference_unverified) / total claims |

The `compliance` weight profile is used throughout (Reading 20%, Math 35%,
Scope 30%, Reasoning 15%).

---

## Artefact inventory

| Path | Description |
|------|-------------|
| `batch_results_v2/**/*_audit.json` | 203 raw audit files (source of truth) |
| `batch_results_v2/whitepaper_stats.json` | Stored headline stats (generate via `python src/analyze.py batch_results_v2/`) |
| `batch_results_v2/whitepaper_stats_ci.json` | Stored bootstrap CIs (generate via `python scripts/stats_ci.py`) |
| `batch_results_v2/per_model_summary.csv` | Tabular per-model summary |

---

## Tests

```bash
pytest tests/test_evaluation.py -v
```

The test suite covers: correct exit codes, output file creation, PASS
confirmation for both full-panel and CI verification, matched subset
identification.

---

## Reproducibility guarantee

Both scripts are fully deterministic given the same committed inputs. The
bootstrap uses `random.Random(20260506)` from the Python standard library,
which produces the same draw sequence on any platform. Identical input
produces identical output, every time.
