# Project Armour v0.4 — Summary for Compliance, Risk, and Audit Professionals

*A non-technical overview for compliance officers, risk managers, and audit professionals evaluating AI-generated financial analysis.*

---

## The compliance problem with AI-generated financial text

Generative language models are now routinely used to produce investment summaries, earnings-call recaps, and research notes. This is happening with or without formal approval in many organisations. The compliance problem is not that these tools exist -- it is that they produce confident, plausible, and difficult-to-detect factual errors at a rate no practitioner has reliably quantified.

The Project Armour v0.4 evaluation measured this directly. Across 7,372 audited claims drawn from 30 US large-cap earnings press releases, using four frontier models with locked prompts:

- The strongest model in the panel (GPT-5.5 Pro) fabricated on approximately **5% of audited claims** -- assertions with no traceable basis in the source document.
- The model marketed as the premium "extended thinking" option (Claude Opus 4.7) fabricated on approximately **10.6% of audited claims** -- more than twice the rate of the strongest model.

A fabricated claim is not a paraphrase error or a rounding difference. It is an assertion about a specific number, entity, or event that does not exist in the source document. In an investment summary, that means a revenue figure, a management quote, a guidance number, or a dividend announcement that the company never reported.

**A compliance officer cannot defend a sign-off on the basis that the analyst skim-read the output.** Without a structured audit trail, every AI-assisted note carries undocumented model risk.

---

## Why existing mitigations are insufficient on their own

### "Use a better model"

The evaluation evidence contradicts this directly. The model marketed as the most capable reasoning option produced the highest fabrication rate in the panel. Fabrication is not eliminated by capability; in some cases it appears to increase as models become more confident and fluent in their outputs.

### "Use an LLM to check the LLM"

An LLM judge shares the same training distribution and the same failure modes as the model under test. When a model fabricates a plausible-sounding figure, a judge model trained on similar data is likely to agree with it. The judge cannot reliably detect the class of error it would itself produce. This is a structural problem, not a calibration problem.

### "Use retrieval-augmented generation (RAG)"

RAG retrieves relevant source material and provides it to the model as context. This grounds the input. It does not constrain the output. The model remains free to interpolate between retrieved facts, smooth over gaps in the source, and embellish its narrative. RAG reduces fabrication in many cases but does not eliminate it, and it does not produce an auditable record of which specific source sentence supports each specific claim.

---

## What Project Armour verifies

Project Armour contains no generative AI in the audit loop. It applies deterministic methods -- pattern matching, arithmetic recomputation, period alignment, token overlap scoring, and optionally sentence-level embedding similarity -- to answer a specific question for each claim in an LLM output:

*What specific passage in the source document supports this assertion, and how confident is the match?*

The result is a **per-claim ledger** covering every sentence in the LLM output. For each claim, the ledger shows:

- The verdict (`pass`, `derived_pass`, `minor_drift`, `inference_unanchored`, `inference_unverified`, `fail`, or `fabrication`).
- The source sentence that the claim was anchored to, or an explicit note that no anchor was found.
- The checks that were run (numeric consistency, arithmetic recompute, period alignment, etc.).
- A domain score breakdown across four dimensions: Document Reading, Math, Scope, and Reasoning.

The same source document and LLM output will always produce the same ledger. The audit cannot fabricate an explanation because it cannot generate text.

---

## What the per-claim ledger gives a reviewer

A per-claim ledger is categorically different from an aggregate score. A statement that "this summary is 72% accurate" is not a citable audit record. A statement that "claim 14 asserts revenue grew 12%, here is the source sentence it was anchored to, and the numbers match within 1%" is.

For a compliance reviewer, the ledger provides:

- **Fabrications flagged explicitly.** Every claim with no traceable source anchor is identified. The reviewer does not need to read the full output against the full source to find them.
- **Fails flagged explicitly.** Claims that contradict or misstate the source are identified with the specific source passage they conflict with.
- **Inferences separated from restatements.** Analytical interpretation is labelled as such and can be handled under a different review standard from factual claims.
- **A citable record.** The JSON and HTML outputs are self-contained artefacts that can be retained as evidence of review.

---

## What Armour does not guarantee

The following limitations are material and should be understood before deployment:

**Source consistency, not world truth.** Armour checks LLM output against the supplied source document. If the source contains an error, Armour will pass a claim that correctly restates that error. An Armour pass means "consistent with the press release", not "factually correct about the company".

**Human review of inferences is required.** Analytical inferences -- interpretation of what a number implies, assessment of management credibility, reasoning about risks -- are flagged as `inference_unanchored` or `inference_unverified`. Armour does not condemn these claims; it flags them for human review. The audit produces a ledger, not a verdict on analytical quality.

**Anchoring errors are deterministic and inspectable.** Armour's error mode is not fabrication -- it is incorrect anchoring or misclassification. These errors are deterministic (the same input always produces the same error), and the full reasoning chain is visible in the claim ledger. A reviewer can inspect any individual claim's verdict and override it.

**Finance domain scope.** The v0.4 evaluation covers US large-cap earnings press releases. Performance on 10-K filings, broker research notes, central-bank publications, transcripts, or non-English sources has not been characterised at this scale.

**Human sign-off is required.** Armour is designed to reduce the burden on a compliance reviewer, not to replace one. The final compliance determination remains a human responsibility.

---

## Running the zero-key demonstration

No API keys are required to run the demonstration. It shows all five verdict types the system can produce:

```bash
pip install -e .
armour demo
```

This writes two files to your working directory: `demo_output/audit.json` (machine-readable) and `demo_output/audit.html` (human-readable per-claim ledger). The HTML file can be opened in any browser with no server required.

The five demonstration claims cover: a faithful restatement of a stated figure (`pass`), a correctly derived growth calculation (`derived_pass`), a reasonable but unanchored inference (`inference_unanchored`), a contradiction of the source figure (`fail`), and a board announcement that does not appear in the source at all (`fabrication`).

---

## Evaluation reproducibility

The v0.4 headline numbers can be verified from committed artefacts without any API keys or network access:

```bash
pip install -e ".[dev]"
python evaluation/reproduce_v04.py   # verifies 7,372 claims, prints PASS
python evaluation/bootstrap_ci.py    # verifies 95% confidence intervals, prints PASS
pytest                               # 44 tests, all offline
```

Full methodology, metric definitions, and the per-model breakdown are in `WHITEPAPER.md` and `evaluation/README.md`.
