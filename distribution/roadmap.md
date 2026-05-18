# Project Armour — Open-Source Roadmap

*Planned improvements, not completed work. Items are listed in rough priority order within each version. Versions are indicative milestones, not time-boxed sprints.*

---

## v0.5 — Table extraction hardening

**Motivation:** The v0.4 evaluation was conducted on well-formed SEC EDGAR press releases. Poorly formatted tables (misaligned PDF-to-text extraction, HTML tables flattened to prose, multi-column layouts) currently degrade anchor quality on numeric claims. This is the most common source of false `fail` verdicts on supportable numeric assertions.

**Planned work:**

- Structured table parser for HTML press releases (SEC EDGAR inline XBRL and HTML exhibit formats).
- Improved PDF table recovery using column-alignment heuristics and whitespace analysis.
- Label disambiguation for financial line items that appear under multiple headings (e.g. "Revenue" vs "Net revenues" vs "Total revenues").
- Calibration study comparing anchor quality before and after on a labelled subset.
- Regression test set derived from the v0.4 artefacts to guard against regressions on well-formed tables.

---

## v0.6 — Richer financial statement support

**Motivation:** The v0.4 evaluation covers press releases. Audit practitioners and compliance teams work with a broader document set: 10-K and 10-Q Item 7 (MD&A), analyst transcripts, broker research notes. Each has a distinct structure and language pattern.

**Planned work:**

- Source parser profiles for 10-K MD&A, earnings-call transcripts, and broker notes.
- Cross-period anchoring: verify claims against prior-period figures from a second source document (e.g. audit a current-quarter summary against both the current and prior-quarter press releases).
- `guidance_claim` claim type: detect and separately score forward-looking statements against stated guidance ranges.
- Hedging-marker detection: flag claims using hedging language ("approximately", "around", "roughly") with a distinct `approximate_match` verdict rather than a precision-failure.
- Evaluation on a held-out set of 10-K MD&A sections to characterise anchor quality in long-form filings.

---

## v0.7 — Benchmark expansion

**Motivation:** The v0.4 evaluation is a single dataset, single prompt configuration, single set of model versions. Reproducible benchmarks require multiple configurations and independent replication.

**Planned work:**

- Expand the ticker universe from 30 to 100+ (additional sectors: utilities, real estate, materials; non-US large-caps where English press releases are available).
- Multi-round evaluation: re-run the panel with updated model versions as they are released, preserving the locked prompt protocol from Appendix A.
- Prompt sensitivity study: measure how fabrication rates shift across three prompt variants (the current locked prompts, a more constrained "verbatim only" prompt, a less constrained "free analysis" prompt).
- Inter-annotator agreement study: sample 200 claims and have two independent reviewers assign verdicts manually; compute agreement with Armour's verdicts to characterise classification error rates.
- Public leaderboard: publish the accuracy and fabrication metrics for each model version under a standardised protocol so the evaluation can be independently extended.

---

## v0.8 — API and integration hardening

**Motivation:** Moving from a research tool to a production-ready compliance integration requires hardened API contracts, authentication, structured error reporting, and audit-log retention.

**Planned work:**

- Versioned API contracts with explicit deprecation policy (`/v1/audit`, `/v1/batch`).
- Authentication and per-key rate limiting for `armour serve`.
- Structured error codes and machine-readable error payloads.
- Audit-log retention: append-only event log of every audit request, input hash, verdict summary, and timestamp.
- Signed audit output: HMAC of the full audit JSON so downstream consumers can verify the ledger has not been modified.
- Formal schema for `audit.json` with JSON Schema document and backward-compatibility guarantees.
- Webhook support for async batch jobs.

---

## Possible v1.0 criteria

v1.0 is not a date target. It represents a set of quality and reproducibility thresholds. Tentative criteria:

1. **Evaluation coverage.** Benchmark expanded to at least 100 tickers, multiple prompt configurations, and at least two independent evaluation rounds. Per-model accuracy and fabrication rates are stable across rounds within bootstrap confidence intervals.

2. **Source form coverage.** Auditor validated on press releases, 10-K MD&A, and earnings-call transcripts, with characterised anchor quality on each.

3. **Anchoring quality characterised.** Inter-annotator agreement study completed. False positive and false negative anchoring rates documented for each source type.

4. **API stability.** Versioned API with documented contracts. At least one point release with no breaking changes.

5. **Independent replication.** At least one external researcher or team has run `evaluation/reproduce_v04.py` (or its successor) on an independent installation and confirmed the PASS result.

6. **Reviewer console.** Lightweight web UI for compliance reviewers to triage, annotate, and sign off individual claims, with a structured export for audit records.

---

## What is not on the roadmap

- **Generative AI in the audit loop.** This is a deliberate design constraint, not a missing feature. The audit will not use an LLM to explain or adjudicate verdicts.
- **Automated compliance sign-off.** Human sign-off is architecturally required, not a gap to be filled.
- **Non-English primary sources.** Out of scope until English-language coverage and benchmarking are mature.

---

*Contributions, issue reports, and pull requests are welcome. See `CONTRIBUTING.md` (to be added at v0.5) for guidelines.*
