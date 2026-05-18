# Project Armour v0.4 — Technical Summary

*For engineers, researchers, and technical due-diligence reviewers.*

---

## What it is

Project Armour is a deterministic verifier for AI-generated financial text. Given a source document and an LLM-generated output, it produces a per-claim ledger: what verdict each assertion receives, what source sentence backs it, and what checks were run. There is no generative model in the audit loop. Identical input produces an identical ledger, every time. Where the system errs, the errors are deterministic anchoring or classification failures, fully inspectable in the output.

---

## Architecture

### Source parsing

The source document is parsed once into a `SourceFactStore`:

- **Sentences** -- a hybrid splitter handles prose, numbered lists, and bullet points.
- **Numbers** -- regex extraction covering `$5.2B`, `12.3%`, `bps`, `million`, `billion`, signed deltas, and basis-point forms.
- **Periods** -- `Q1`, `FY26`, `YoY`, `YTD`, `TTM`, etc.
- **Entities** -- spaCy NER (`ORG`, `PERSON`, `GPE`, `PRODUCT`, `FAC`, `EVENT`) with a regex fallback for installations without the NLP extras.
- **Table values** -- label/number pairs recovered from press-release-style tables.

### Claim extraction

Every sentence in the LLM output becomes a candidate claim and is typed:

| Type | Trigger |
|---|---|
| `numeric` | Contains a number, percentage, or bps token. |
| `temporal` | Contains a period token. |
| `directional` | Contains directional verbs (expanded, contracted, rose, fell, etc.). |
| `quote` | Contains quoted text or attribution markers. |
| `entity` | Contains a recognised named entity. |
| `inferred` | None of the above. |

Each claim is also classified by **origin** -- the provenance of its content:

- `restatement` -- directly present in source.
- `derived` -- computed from source values.
- `inference` -- analyst-style interpretation.
- `fabrication` -- no detectable source backing.

### Source anchoring

Each claim is anchored to the best-matching source sentence by two methods in sequence:

1. **Token-set Jaccard** (default threshold 0.25). Deterministic, cheap, language-independent.
2. **Optional MiniLM sentence embeddings** (`sentence-transformers/all-MiniLM-L6-v2`). Semantic anchoring for paraphrased restatements. Enabled if installed; gracefully omitted otherwise. MiniLM is a discriminative encoder, not a generative model.

The anchor is preserved end-to-end and printed in the report so a reviewer can read both sides.

### Per-claim checks

| Check | Purpose |
|---|---|
| `numeric_consistency` | Asserted numbers exist in source within tolerance. |
| `arithmetic_recompute` | When a number is derived (growth %, margin), recompute from source values. |
| `period_alignment` | Period tags in the claim match the period the source reports for. |
| `direction_check` | Sign of directional verbs matches sign of underlying delta. |
| `scope_fingerprint` | All entities and numbers in the claim trace back to the source. |
| `source_presence` | A source anchor was found above the overlap threshold. |
| `entity_presence` | All named entities in the claim appear in the source entity set. |

### Verdict ladder

| Verdict | Meaning |
|---|---|
| `pass` | Restates a fact present in the source. |
| `derived_pass` | Derived from the source via verifiable arithmetic. |
| `minor_drift` | Grounded but contains small wording or rounding drift. |
| `inference_unanchored` | Reasonable inference; no specific source sentence anchors it. |
| `inference_unverified` | Inference whose factual basis could not be deterministically verified. |
| `fail` | Conflicts with or misstates source material. |
| `fabrication` | Asserts entities, numbers, or events absent from the source. |

### Domain scores and profiles

Verdicts aggregate into four domain scores in [0, 1]:

- **Document reading** -- share of claims that anchor cleanly to source sentences.
- **Math** -- pass rate on numeric and derived-numeric claims.
- **Scope** -- share of claims free of out-of-scope entities or numbers.
- **Reasoning** -- handling of inference claims.

The overall score is a weighted average under one of three named profiles:

| Profile | Reading | Math | Scope | Reasoning | Use case |
|---|---:|---:|---:|---:|---|
| `compliance` | 20% | 35% | 30% | 15% | Financial-services audit |
| `balanced` | 25% | 25% | 25% | 25% | General-purpose |
| `research` | 35% | 20% | 15% | 30% | Model-behaviour studies |

---

## Metrics (v0.4 evaluation)

**Setup:** 203 (model, ticker, task) pairs across 30 sector-diversified US large-cap earnings press releases. Two tasks per source: a 400-500 word summary and a 500-600 word analysis. Locked, identical prompts across all models (see WHITEPAPER.md Appendix A). Audited under the `compliance` profile.

**Accuracy** = `(pass + derived_pass + minor_drift) / total claims`

**Fabrication rate** = `fabrication / total claims`

| Model | Pairs | Claims | Accuracy | Accuracy 95% CI | Fabrication | Fabrication 95% CI |
|---|---:|---:|---:|---:|---:|---:|
| GPT-5.5 Pro | 29 | 742 | 74.3% | 69.4-78.6% | 5.1% | 3.5-6.9% |
| OpenAI o3 | 55 | 2,038 | 71.5% | 68.1-74.7% | 5.3% | 3.9-6.9% |
| Claude Sonnet 4.6 | 60 | 2,372 | 59.6% | 56.9-62.3% | 8.5% | 6.7-10.4% |
| Claude Opus 4.7 | 59 | 2,220 | 60.0% | 57.0-62.9% | 10.6% | 8.7-12.7% |

CIs are 95% cluster bootstrap, resampling (ticker, task) cells with replacement, 5,000 draws, seed 20260506.

**Statistical notes:**
- The OpenAI-vs-Anthropic accuracy gap is robust: OpenAI lower bounds (68-69%) do not overlap Anthropic upper bounds (62-63%).
- The OpenAI-vs-Anthropic fabrication gap is robust: Opus lower bound (8.7%) exceeds both OpenAI upper bounds (6.9%).
- The Opus-vs-Sonnet fabrication difference (10.6% vs 8.5%) is directional but not statistically robust at 95% confidence -- the CIs overlap.
- The ordering is stable across a fully balanced 13-ticker matched subset (104 pairs, all 4 models present).

---

## Reproducibility pack

The headline numbers are fully reproducible from committed artefacts without API keys, network access, or LLM inference:

```bash
pip install -e ".[dev]"

# Zero-key smoke test
armour demo

# Reproduce headline table (7,372 claims, 203 pairs, 4 models)
python evaluation/reproduce_v04.py   # exits: PASS

# Reproduce 95% cluster-bootstrap CIs
python evaluation/bootstrap_ci.py   # exits: PASS

# Full test suite
pytest   # 44 tests
```

The `evaluation/` directory contains:
- `reproduce_v04.py` -- reads `batch_results_v2/` artefacts, computes accuracy/fabrication/fail per model, compares to `whitepaper_stats.json`, exits non-zero if any row diverges.
- `bootstrap_ci.py` -- cluster bootstrap (5,000 draws, seed 20260506), compares to `whitepaper_stats_ci.json`, exits non-zero if any CI bound diverges.
- `outputs/` -- generated CSVs and markdown tables.
- `README.md` -- metric definitions and full methodology.

---

## CI and determinism guarantees

GitHub Actions (`.github/workflows/ci.yml`) runs on Python 3.10 and 3.11, ubuntu-latest, on every push:

1. `pip install -e ".[dev]"` -- clean install.
2. `armour demo` -- zero-key smoke check.
3. `python evaluation/reproduce_v04.py` -- headline numbers verified.
4. `python evaluation/bootstrap_ci.py --draws 100` -- bootstrap code-execution check (non-canonical draw count skips stored-artefact verification).
5. `pytest` -- full 44-test suite including JSON/HTML determinism tests.

**Determinism scope:** The HTML report (`audit.html`) and JSON output (`audit.json`) are byte-identical across runs for identical input. This is verified by `tests/test_determinism.py` and `tests/test_demo.py`. The report renderer contains no `datetime.now()` call, no random IDs, and no machine-specific output.

**What CI does not verify:** LLM output generation (`armour generate`, `armour batch`) requires API keys. Enhanced NER and semantic anchoring require `pip install -e ".[nlp]"`.

---

## Limitations

- **Source consistency, not world truth.** If the source document is wrong, Armour will pass a wrong-but-restated claim. A pass means "consistent with the source", not "factually correct".
- **Sentence-level anchoring.** Claims synthesising information from multiple non-adjacent sentences may anchor weakly. Arithmetic recompute partially mitigates this for numeric claims.
- **Table and structure extraction.** Badly-formed source tables (misaligned PDF extraction, HTML tables as prose) degrade anchor quality. The heuristics are calibrated for well-formed press releases.
- **Anchoring threshold trade-off.** The default Jaccard threshold (0.25) is a precision/recall trade-off calibrated for press-release prose. Other source types may need adjustment.
- **Inference classification.** The boundary between `inference_unanchored` and `fabrication` is heuristic-based, deterministic, and inspectable, but a reviewer may disagree with individual calls.
- **Finance domain scope.** The v0.4 evaluation covers US large-cap earnings press releases only. Other source types have not been characterised at this scale.
- **Model and prompt dependence.** The evaluation covers four specific model versions with locked prompts. Different prompt configurations may shift fabrication rates substantially.
- **Human sign-off required.** Armour produces a ledger. A qualified human makes the compliance determination.
