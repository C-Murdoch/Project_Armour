# Project Armour

**A deterministic verification layer for AI-generated financial analysis.**

[![CI](https://github.com/C-Murdoch/projectarmour/actions/workflows/ci.yml/badge.svg)](https://github.com/C-Murdoch/projectarmour/actions/workflows/ci.yml)
[![License: Apache 2.0](https://img.shields.io/badge/License-Apache_2.0-blue.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Version](https://img.shields.io/badge/version-0.4-green.svg)](WHITEPAPER.md)
[![Evaluation](https://img.shields.io/badge/audited_claims-7%2C372-orange.svg)](WHITEPAPER.md)

> *"The marketed flagship LLM has the highest fabrication rate in the panel."*
>, Project Armour v0.4 evaluation, May 2026

Project Armour is a verifier for AI-generated financial analysis that contains **no generative AI in the audit loop**. Given a source document (earnings release, transcript, 8-K) and an LLM-generated output, it returns a per-claim ledger: which source sentence supports each assertion, and how confident the match is. Identical input produces an identical verdict, every time. The verifier cannot hallucinate by construction, because it cannot generate.

It exists because the dominant proposed fixes for LLM hallucination in finance, *"use a better model"* and *"use an LLM-as-judge"*, both fail in characteristic ways, and a compliance officer cannot defend a sign-off with either.

---

## Headline result (v0.4 evaluation)

**7,372 audited claims · 30 sector-diversified US large-cap earnings releases · 4 frontier LLMs · zero LLMs in the audit loop.**

| Model | Claims | Accuracy | **Fabrication** |
|---|---:|---:|---:|
| **GPT-5.5 Pro** | 742 | **74.3 %** | 5.1 % |
| **OpenAI o3** | 2,038 | **71.5 %** | 5.3 % |
| **Claude Sonnet 4.6** | 2,372 | 59.6 % | 8.5 % |
| **Claude Opus 4.7** *(extended thinking, marketed flagship)* | 2,220 | 60.0 % | **10.6 %** |

A *fabrication* is a claim with no traceable anchor in the source document. Every single one is, by definition, an audit failure waiting to happen. The model marketed as the premium reasoning option produced the most of them. **The "use a better model" advice does not survive contact with this dataset.**

Statistical rigour: 95 % cluster-bootstrap confidence intervals (5,000 draws, seed 20260506) on every headline number. The OpenAI-vs-Anthropic accuracy gap is robust on both the full 203-pair panel and a fully balanced 13-ticker matched subset (104 pairs). Full methodology, per-task breakdown, and failure-mode signatures in [`WHITEPAPER.md`](WHITEPAPER.md).

---

## Why this is non-trivial

The two industry-standard fixes both fail:

| Approach | Why it fails |
|---|---|
| **LLM-as-a-judge** | Judge shares the same priors as the model under test. Errors are correlated. The judge agrees with the wrong answer. |
| **RAG / better grounding** | Grounds the *input*. Does not constrain the *output*. The model still interpolates and embellishes. |

The missing primitive is a non-generative verifier, a system that answers, for each claim in an LLM output, *what specific source content backs this, and how confident are we in the match?*, without itself being subject to hallucination. That's what Armour is.

---

## Install

```bash
git clone https://github.com/<your-username>/projectarmour.git
cd projectarmour
python -m venv .venv
source .venv/bin/activate          # on Windows: .\.venv\Scripts\Activate.ps1
pip install -e .
# Optional: enhanced NER + semantic anchoring
pip install -e ".[nlp]"
python -m spacy download en_core_web_sm
```

Generating LLM outputs (not needed for the audit itself) requires API keys:

```bash
# .env at repo root: DO NOT COMMIT
OPENAI_API_KEY=sk-...
ANTHROPIC_API_KEY=sk-ant-...
```

---

## Try it without API keys

No OpenAI or Anthropic key required. The `demo` command audits a bundled fictional earnings release against a bundled LLM-style output, showing all five verdict types the system can produce.

```bash
pip install -e .
armour demo
```

This writes `demo_output/audit.json` and `demo_output/audit.html` to your working directory. Open the HTML file for the per-claim source-trace ledger.

The five demo claims and the verdicts they are designed to produce:

| Claim | Verdict | What it demonstrates |
|---|---|---|
| Operating income for the quarter was $68 million. | `pass` | Faithful restatement, verified. |
| Revenue grew by $48 million compared to Q1 2024. | `derived_pass` | 312 - 264 = 48 — arithmetic confirmed. |
| This accelerating ARR growth suggests ... | `inference_unanchored` | Reasonable inference with no source anchor. |
| Q1 2025 revenue declined 5% year over year. | `fail` | Contradicts the +18% figure in the source. |
| The board declared a special cash dividend of $2.50 per share. | `fabrication` | Asserts something absent from the source entirely. |

---

## Quick start

### Audit an existing LLM output

```bash
armour audit \
  --source transcripts/GPC_2024Q4_earnings.txt \
  --output run_output/GPC_gpt4o_summary.txt \
  --profile compliance \
  --save audit.json \
  --report audit.html
```

Open `audit.html` to see the per-claim ledger, verdict, source anchor, and confidence for every assertion.

### Generate + audit across a dataset

```bash
armour batch \
  --dataset transcripts/dataset \
  --models gpt4o claude opus47 gpt55 o3 \
  --openai-concurrency 4 --anthropic-concurrency 4 \
  --audit-workers 4 \
  --output batch_results_v2
```

The runner is parallel, retry-aware, and resumable. Re-running skips files that already exist.

### Run as an HTTP service

```bash
armour serve --port 8080
```

```bash
curl -X POST http://127.0.0.1:8080/audit \
  -H "Content-Type: application/json" \
  -d '{ "source": "...", "output": "...", "profile": "compliance" }'
```

OpenAPI docs at `http://127.0.0.1:8080/docs`.

---

## How it works

The auditor is built to a single hard constraint: **no generative AI in the audit loop.** Identical input → identical verdict. Every time.

1. **Source parsing**, spaCy NER + regex extraction → structured fact store of sentences, entities, numbers (with units / periods), dates, quotes, hedging markers, table values.
2. **Claim extraction**, every sentence in the LLM output classified by *type* (numeric, temporal, directional, quote, entity, inferred) and by *origin* (restatement, derived, inference, fabrication).
3. **Anchoring**, token-set Jaccard with sentence-embedding fallback (MiniLM via `sentence-transformers`, discriminative, *not* generative).
4. **Per-claim checks**, numeric tolerance, arithmetic recompute, period alignment, direction sign-check, scope fingerprint, source presence, entity presence.
5. **Verdict ladder**, seven graduated outcomes from `pass` to `fabrication`. See below.
6. **Domain scores**, Reading, Math, Scope, Reasoning, aggregated under a named profile (compliance / balanced / research).

### Verdict ladder

| Verdict | Meaning |
|---|---|
| `pass` | Restates a fact present in the source. |
| `derived_pass` | Derived from the source via verifiable arithmetic. |
| `minor_drift` | Grounded but contains small wording / rounding drift. |
| `inference_unanchored` | Reasonable inference, no specific source sentence anchors it. |
| `inference_unverified` | Inference whose factual basis could not be deterministically verified. |
| `fail` | Conflicts with or misstates source material. |
| `fabrication` | Asserts entities, numbers, or events absent from the source. |

### Weight profiles

| Profile | Reading | Math | Scope | Reasoning | Use case |
|---|---:|---:|---:|---:|---|
| `compliance` | 20 % | 35 % | 30 % | 15 % | Financial services audit (default) |
| `balanced` | 25 % | 25 % | 25 % | 25 % | General-purpose |
| `research` | 35 % | 20 % | 15 % | 30 % | Model-behaviour studies |

---

## Repository layout

```
src/
  V1.py                    Audit pipeline (claims → verdicts → scores). Pure deterministic.
  llm_panel.py             LLM provider panel with retries + caching. Used only for generation.
  batch_runner.py          Parallel orchestrator (per-provider semaphores, process-pool audits).
  report.py                Self-contained HTML report renderer.
  api.py                   FastAPI service.
  cli.py                   Unified `armour` CLI.
  ingest.py                Source-document ingestion utilities.
  harvest_press_releases.py  SEC EDGAR press-release scraper.
  discover_transcripts.py  Transcript discovery helper.
  analyze.py               Aggregate batch results to CSV / markdown stats.
transcripts/
  GPC_2024Q4_earnings.txt  Single-ticker demo source.
  dataset/                 30-ticker evaluation corpus (v0.4).
samples/
  sample_transcript.txt    Minimal demo source (no API keys needed).
  demo_compliance.json     Pre-run audit fixture (compliance profile).
  demo_balanced.json       Pre-run audit fixture (balanced profile).
  demo_research.json       Pre-run audit fixture (research profile).
scripts/
  determinism_check.py     Re-audits a sample of batch_results_v2 and confirms identical verdicts.
  stats_ci.py              Bootstrap 95% CIs for the whitepaper headline numbers.
batch_results_v2/          Committed evaluation evidence (30 tickers × 4 models × 2 tasks).
evaluation/
  reproduce_v04.py         Reproduce headline stats from committed artefacts (no API keys).
  bootstrap_ci.py          Reproduce 95% CIs from committed artefacts (no API keys).
  outputs/                 Generated CSVs and markdown tables.
  README.md                Methodology, metric definitions, how to run.
```

---

## Evaluation reproducibility

The v0.4 headline numbers are fully reproducible from the committed `batch_results_v2/` artefacts.

```bash
python evaluation/reproduce_v04.py   # verifies 7,372 claims / 203 pairs / all 4 models
python evaluation/bootstrap_ci.py    # verifies 95% CIs (5,000 draws, seed 20260506)
```

Both scripts exit with `PASS` when the computed numbers match the stored artefacts exactly. No API keys required. See [`evaluation/README.md`](evaluation/README.md) for full methodology and metric definitions.

---

## Development

**Install and run tests**

```bash
pip install -e ".[dev]"
pytest
```

**Run the zero-key demo**

```bash
armour demo
```

Opens `demo_output/audit.html` with a per-claim source-trace ledger.

**Reproduce v0.4 headline numbers**

```bash
python evaluation/reproduce_v04.py   # verifies 7,372 claims, prints PASS
python evaluation/bootstrap_ci.py    # verifies 95% CIs (5,000 draws), prints PASS
```

**What CI verifies** (`.github/workflows/ci.yml`, Python 3.10 and 3.11)

- Clean install via `pip install -e ".[dev]"`
- `armour demo` runs without API keys or model downloads
- v0.4 headline numbers and 95% CIs reproduce exactly from committed artefacts
- All 37 tests pass

**What CI does not verify** (requires API keys or the `[nlp]` optional install)

- LLM output generation (`armour generate`, `armour batch`) - requires `OPENAI_API_KEY` / `ANTHROPIC_API_KEY`
- Enhanced NER and semantic anchoring - requires `pip install -e ".[nlp]"` and `python -m spacy download en_core_web_sm`