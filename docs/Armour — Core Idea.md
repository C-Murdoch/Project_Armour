# Project Armour — Core Idea
*April 2026*

---

## The Problem

AI is being used to read documents and produce analysis in financial services. The outputs look credible. But they fail in ways that are hard to spot:

- The model misrepresents what the document actually said (source drift)
- The logical chain breaks down even when the inputs are right (reasoning hallucination)
- The model pulls in information from outside the document entirely (scope creep)
- The maths is wrong

Existing solutions (RAG, fine-tuning, retrieval) are upstream prevention tools. Nobody has clearly built a **downstream audit layer** — something that takes an already-generated AI output and systematically verifies it.

That's the white space.

---

## The Breakthrough

The original v1 approach used an LLM (Claude) to audit other LLMs. That's circular — one AI judging another AI's reading of a document. A finance audience will immediately see through it and the methodology collapses.

The real architecture: **the verification layer cannot be generative AI**. It has to be deterministic programs and classical (discriminative) ML. These don't generate — they classify, compare, and compute. No circularity.

---

## Four Verification Domains

### 1. Document Reading

LLMs don't read — they tokenise and predict. This means they're systematically unreliable on:
- Exact figures
- Precise hedging language
- What's absent as much as what's present

**How to verify without AI:**
Parse the source document into a structured representation — entities, numbers, dates, quotes, relationships — using classical NLP tools (SpaCy, Stanford NLP). Do the same to the LLM output. Compare the two structured representations deterministically.

- Numeric claim in output that has no matching number in source → flagged
- Entity in output that has no anchor in source → flagged
- Sentiment/certainty assigned to a statement that contradicts the source's hedging language → flagged

**The interesting research angle:** different LLMs fail at document reading in different ways. GPT-4 is confident but confabulates specifics. Claude hedges but over-interprets sentiment. Gemini has tokenisation quirks around numbers. There's also the "lost in the middle" problem — attention in long documents weights the beginning and end, so content buried mid-document is systematically underrepresented. Different models have different attention profiles. That's measurable and mappable.

---

### 2. Maths

Most tractable area. Fully deterministic.

Extract every numerical claim from the LLM output. Extract the underlying raw figures from the source. Compute the stated relationship independently. Compare.

> LLM says: "revenue grew 8.3%"
> Source says: Q4 2024 revenue $5.2B, Q4 2023 revenue $4.8B
> Compute: (5.2 - 4.8) / 4.8 = 8.33% → pass
> If it says 12% → fail

No ML. Just arithmetic. The interesting question is how often each LLM gets maths wrong even when it had the right raw inputs — which tells you about numerical reasoning failure independent of document reading failure.

---

### 3. Data from the Internet

A fingerprinting problem.

Every entity, number, and fact in the LLM output either appears in the source document or it doesn't. String matching + entity extraction. Anything in the output with no anchor in the source is flagged as potential scope creep — the model introduced it from training data or web access.

Perplexity (web-augmented) is the critical test case here. Some of the externally-sourced information might even be factually correct — but for the audit use case it's still a problem, because the firm is asking the AI to work from the document, not from its broader knowledge.

---

### 4. Reasoning

Hardest to verify deterministically but partially tractable:

- **Temporal consistency** — did the model confuse quarterly vs. YTD, mix up periods? Structured date/period check.
- **Directional accuracy** — did the model say margin expanded when it contracted? Sign comparison on extracted numbers.
- **Logical contradiction** — use Natural Language Inference (NLI) models (BERT-class, discriminative, not generative) to classify whether a conclusion entails, contradicts, or is neutral to the stated premises.

NLI is legitimate here because it's not generative — it classifies. No circularity.

---

## The Technical Architecture

```
Source Document
      │
      ▼
┌─────────────────────┐
│   Document Parser   │  → structured fact store (entities, numbers, dates, quotes)
└─────────────────────┘
                          LLM Output
                               │
                               ▼
                    ┌─────────────────────┐
                    │   Claim Extractor   │  → typed, discrete assertions
                    └─────────────────────┘
                               │
                               ▼
┌──────────────────────────────────────────────┐
│              Comparison Engine               │
│                                              │
│  Numeric claims   →  arithmetic check        │
│  Entity claims    →  string/entity match     │
│  Logical claims   →  NLI classification      │
│  Temporal claims  →  period consistency      │
│  Scope claims     →  source fingerprinting   │
└──────────────────────────────────────────────┘
                               │
                               ▼
                    ┌─────────────────────┐
                    │   Confidence Score  │  → per claim, per domain, overall
                    └─────────────────────┘
```

One legitimate use of lightweight ML: **embedding similarity**. Using vector embeddings (not generative) to catch paraphrased claims that subtly change meaning. Cosine similarity between a claim embedding and the nearest source sentence embedding — below a threshold, flag it. Not circular because embeddings don't generate, they represent.

---

## What Makes This Novel

The product isn't "hallucination detection" — that space is crowded and mostly upstream (prevent the model from going wrong). This is **downstream audit**: take an output that's already been generated, already been sent to a client or used in a decision, and verify it systematically.

The non-generative architecture is the real differentiator. A firm can trust an audit layer that computes — they can't trust one that relies on another LLM's judgment.

---

## The Research Angle (for Murdoch Capital piece)

The most valuable finding won't be a single score. It'll be **failure mode profiles** — the characteristic way each LLM breaks down at document reading. If you can show that:

- GPT-4 systematically over-states certainty of hedged guidance
- Claude systematically drops numerical qualifiers
- Gemini systematically mishandles period comparisons

…that's actionable intelligence for a compliance function choosing which model to use, and for what tasks.

---

## Status

- [x] Idea locked
- [x] Source documents chosen (GPC Q4 2024, KeyCorp Q3 2024, Prudential Q4 2024)
- [ ] Build document parser + structured fact extractor
- [ ] Build claim extractor (typed assertions from LLM output)
- [ ] Build comparison engines (arithmetic, string match, NLI, temporal)
- [ ] Run against all four LLMs
- [ ] Map failure mode profiles
- [ ] Write research piece
