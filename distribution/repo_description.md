# GitHub Repository Assets

## Primary description (under 350 characters)

Deterministic verification layer for AI-generated financial analysis. Parses every claim in an LLM output against its source document and returns a per-claim ledger: verdict, source anchor, and checks run. No generative AI in the audit loop. Zero-key demo included. Full evaluation: 7,372 claims across 4 frontier models.

*(284 characters)*

---

## Alternative descriptions

**Alternative 1 (technical emphasis)**
Non-generative auditor for LLM-generated financial text. Regex + arithmetic + token-overlap anchoring produces a per-claim pass/fail/fabrication ledger for any source-output pair. No sampling, no hallucination. Evaluated on 7,372 claims across GPT-5.5 Pro, o3, Claude Opus 4.7, Sonnet 4.6.

**Alternative 2 (compliance emphasis)**
Claim-level audit trail for AI-generated earnings summaries and research notes. Deterministic verdict ladder (pass / derived_pass / inference / fail / fabrication) with source-sentence tracing. Designed for compliance sign-off. Zero API keys needed to run the demo.

**Alternative 3 (concise)**
Deterministic claim verifier for AI-generated financial analysis. No LLMs in the audit loop. Per-claim ledger with source anchors. Evaluated across 7,372 claims from 4 frontier models on 30 US large-cap earnings releases.

---

## Suggested GitHub topics / tags

```
llm
hallucination-detection
financial-analysis
compliance
audit
deterministic
natural-language-processing
earnings-analysis
fact-checking
python
```

---

## Suggested pinned repo blurb

*(Displayed on the GitHub repository page below the description. ~200-300 words.)*

**Project Armour** audits AI-generated financial analysis against its source document, claim by claim, without using any generative AI in the process. It answers: *which specific source sentence backs each assertion, and how confident is the match?*

**Zero-key demo:**
```bash
pip install -e .
armour demo          # produces audit.json + audit.html
```

**v0.4 headline result** across 7,372 claims, 30 sector-diversified US large-cap earnings releases, 4 frontier models:

| Model | Accuracy | Fabrication |
|---|---|---|
| GPT-5.5 Pro | 74.3% | 5.1% |
| OpenAI o3 | 71.5% | 5.3% |
| Claude Sonnet 4.6 | 59.6% | 8.5% |
| Claude Opus 4.7 | 60.0% | **10.6%** |

The marketed flagship model produced the highest fabrication rate. The "use a better model" advice does not survive contact with this dataset.

The headline numbers are fully reproducible from committed artefacts. No API keys required:
```bash
python evaluation/reproduce_v04.py   # prints PASS
python evaluation/bootstrap_ci.py    # prints PASS
pytest                               # 44 tests
```

Full methodology, confidence intervals, per-task breakdown, and limitations: see `WHITEPAPER.md`.
