# Project Armour v0.4.0 — Release Notes

*May 2026*

---

## Summary

Project Armour v0.4.0 is the first public release of a deterministic verification layer for AI-generated financial analysis. It contains no generative AI in the audit loop. Given a source document and an LLM-generated output, it produces a per-claim ledger: what verdict each assertion receives, what source sentence backs it, and what checks were run. Identical input always produces an identical ledger.

The v0.4.0 release includes:
- The complete deterministic audit pipeline (`src/V1.py`)
- A unified CLI (`armour audit | generate | batch | serve | report | demo`)
- An HTTP API (`armour serve`)
- A self-contained HTML report renderer with verdict filtering
- A zero-API-key demo command (`armour demo`)
- A committed evaluation dataset: 7,372 audited claims across 4 frontier LLMs and 30 sector-diversified US large-cap earnings releases
- A full reproducibility pack: scripts, artefacts, and 44 tests that verify the headline numbers without API keys

---

## Key features

### Deterministic audit pipeline

All verification is classical and deterministic: regex extraction, arithmetic recompute, period alignment, scope fingerprinting, and token-set Jaccard anchoring. An optional sentence-embedding step (MiniLM via `sentence-transformers`) provides semantic anchoring when installed, but is not required. No LLM is called during auditing.

### Seven-verdict ladder

Claims are classified as `pass`, `derived_pass`, `minor_drift`, `inference_unanchored`, `inference_unverified`, `fail`, or `fabrication`. The distinction between an inference and a fabrication matters for compliance review: one flags analytical judgement for human adjudication, the other flags invented content.

### Per-claim HTML ledger

`armour report` and `armour demo` produce a self-contained HTML document showing every claim, its verdict, its source anchor, and the checks that were run. No external CDN, no server required. The report is byte-identical across runs given the same input.

### Profile-weighted scoring

Three named profiles (`compliance`, `balanced`, `research`) weight the four domain scores (Document Reading, Math, Scope, Reasoning) differently. The weights are explicit; they are not hidden inside an opaque aggregate score.

### Zero-key demo

```bash
pip install -e .
armour demo
```

Produces `demo_output/audit.json` and `demo_output/audit.html` using bundled example files. No API keys required.

### Reproducibility pack

```bash
python evaluation/reproduce_v04.py   # PASS: headline numbers verified
python evaluation/bootstrap_ci.py    # PASS: 95% CIs verified
pytest                               # 44 tests, all pass
```

All three commands run offline. The 95% cluster-bootstrap confidence intervals (5,000 draws, seed 20260506) are reproducible to the last decimal place on any platform using the Python standard library.

### GitHub Actions CI

Python 3.10 and 3.11, ubuntu-latest. CI verifies: clean install, zero-key demo, headline number reproduction, bootstrap code execution, and 44-test suite on every push to main.

---

## v0.4 evaluation result

**7,372 audited claims. 203 (model, ticker, task) pairs. 30 sector-diversified US large-cap earnings press releases. 4 frontier LLMs. Zero LLMs in the audit loop.**

| Model | Claims | Accuracy | Accuracy 95% CI | Fabrication | Fabrication 95% CI |
|---|---:|---:|---:|---:|---:|
| GPT-5.5 Pro | 742 | 74.3% | 69.4-78.6% | 5.1% | 3.5-6.9% |
| OpenAI o3 | 2,038 | 71.5% | 68.1-74.7% | 5.3% | 3.9-6.9% |
| Claude Sonnet 4.6 | 2,372 | 59.6% | 56.9-62.3% | 8.5% | 6.7-10.4% |
| Claude Opus 4.7 | 2,220 | 60.0% | 57.0-62.9% | 10.6% | 8.7-12.7% |

Accuracy = `(pass + derived_pass + minor_drift) / total claims`. Fabrication = claims with no traceable anchor in the source. CIs are 95% cluster bootstrap (5,000 draws, seed 20260506, resampling cells with replacement).

The OpenAI-vs-Anthropic accuracy and fabrication gaps are statistically robust on both the full 203-pair panel and a balanced 13-ticker matched subset. The Opus-vs-Sonnet fabrication difference is directional but the 95% CIs overlap; see WHITEPAPER.md Section 4.3 for the full matched-subset analysis.

---

## Install

```bash
git clone https://github.com/C-Murdoch/projectarmour.git
cd projectarmour
pip install -e .

# Optional: enhanced NER and semantic anchoring
pip install -e ".[nlp]"
python -m spacy download en_core_web_sm

# Development (tests, linting)
pip install -e ".[dev]"
pytest
```

API keys are only required to regenerate LLM outputs (`armour generate`, `armour batch`). The audit pipeline, demo, and reproducibility pack run without any API keys.

---

## Known limitations

- **Source consistency, not world truth.** Armour checks LLM output against the supplied source document. A pass means "consistent with the source", not "factually correct about the company".
- **Finance domain scope.** The v0.4 evaluation covers US large-cap earnings press releases. Performance on 10-K filings, broker notes, transcripts, or non-English sources has not been characterised at this scale.
- **Table extraction.** Badly-formed source tables degrade anchor quality on numeric claims. Improved table parsing is planned for v0.5.
- **Human sign-off required.** Armour produces a ledger. A qualified human makes the compliance determination.
- **Sentence-level anchoring.** Claims synthesising information from non-adjacent source sentences may anchor weakly.
- **Model and prompt dependence.** The evaluation covers four specific model versions with locked prompts. Different configurations may shift fabrication rates substantially.

Full limitations are documented in WHITEPAPER.md Section 4.7.

---

## Reproducibility commands

```bash
# Zero-key demo
armour demo

# Reproduce headline table from committed artefacts
python evaluation/reproduce_v04.py

# Reproduce 95% confidence intervals
python evaluation/bootstrap_ci.py

# Full test suite
pytest
```

---

## Links

- Source: https://github.com/C-Murdoch/projectarmour
- Whitepaper: `WHITEPAPER.md`
- Evaluation methodology: `evaluation/README.md`
- Evaluation artefacts: `batch_results_v2/`
