# Project Armour: Executive Summary

*One-page brief · v0.4 · May 2026*

---

## The marketed flagship LLM has the highest fabrication rate in the panel.

| Model | Claims audited | Accuracy | **Fabrication** |
|---|---:|---:|---:|
| **GPT-5.5 Pro** | 742 | 74.3 % | 5.1 % |
| **OpenAI o3** | 2,038 | 71.5 % | 5.3 % |
| **Claude Sonnet 4.6** | 2,372 | 59.6 % | 8.5 % |
| **Claude Opus 4.7** *(extended thinking, the marketed flagship)* | 2,220 | 60.0 % | **10.6 %** |

**7,372 claims · 30 sector-diversified US large-cap earnings releases · 4 frontier LLMs · zero LLMs in the audit loop.**

A *fabrication* is a claim with no traceable anchor in the source document. Every single one is, by definition, an audit failure waiting to happen, and the model marketed as the premium reasoning option produced the most of them. The "use a better model" advice is wrong on this dataset. Reasoning models *editorialise more*, not less.

---

## Why this isn't visible without Project Armour

The two industry-standard ways to verify LLM output both fail in predictable ways:

| Approach | Why it fails |
|---|---|
| **LLM-as-a-judge** | Judge shares the same priors as the model under test. Errors are correlated. The judge agrees with the wrong answer. |
| **RAG / better grounding** | Grounds the *input*. Does not constrain the *output*. The model still interpolates and embellishes. |

A compliance officer cannot defend a sign-off with "we used a smarter model" or "the analyst skim-read it." Trusting an LLM to grade an LLM is structurally circular. You need a verifier that **cannot hallucinate by construction**.

That is what Armour is.

---

## Three findings a buyer should care about

1. **Every frontier model fabricates.** Range: 5.1% (GPT-5.5 Pro) to 10.6% (Claude Opus 4.7). The cleanest model in the panel still invents one in twenty claims. *That is the market.*
2. **Summaries fabricate more than analyses.** Counter-intuitive and audit-relevant: the one-page summary emailed to the PM is the *riskier* artefact. Fabrication concentrates exactly where the model is trying to be precise.
3. **Different models fail differently.** Opus *invents*. Sonnet *misstates*. o3 *drifts*. The right model choice depends on which failure mode your reviewer can catch by hand. No LLM-as-judge produces this signal.

Statistical rigour: 95% cluster-bootstrap CIs (5,000 draws, seed 20260506) on every headline number. The OpenAI-vs-Anthropic gap holds on both the full 203-pair panel and a fully balanced 13-ticker matched subset (104 pairs).

---

## What Armour is

A **deterministic verifier** for LLM-generated financial analysis. Given a source document and an LLM output, Armour returns a per-claim ledger: which source sentence supports each assertion, and how confident the match is. Built on regex extraction, classical NLP, arithmetic recompute, period alignment, scope fingerprinting, and embedding anchoring. **No generative AI in the audit loop.** Identical input → identical verdict, every time.

Surfaces:

- `armour audit`, CLI for one-off audits, JSON + standalone HTML report
- `armour batch`, parallel orchestrator (240 jobs, completed in <35 min on a laptop)
- `armour serve`, FastAPI service, OpenAPI documented, drop-in for any internal workflow
- Three operating profiles: `compliance` (strictest), `balanced`, `research`

---

## Who this is for

Underserved tiers where an LLM-judge is unacceptable:

- **Boutique asset managers ($500m–$10bn AUM)**, use AI-generated research, no in-house model-risk function, cannot defend an LLM-only workflow to a regulator or LP.
- **Independent research firms**, sell research on subscription. A per-note audit ledger is a *credential*, not a cost.
- **Mid-tier bank compliance / MRM**, same regulatory pressure as Goldman / JPM, no internal ML capacity to match. Vendor-supplied deterministic audit is exactly what the SR 11-7 frame is built to consume.

The large incumbents (Bloomberg, FactSet, S&P) will eventually build something like this. They will build it badly first, and to defend their data m