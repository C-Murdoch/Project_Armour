# LinkedIn Launch Post

*Draft for Cameron Murdoch. Tone: sharp, direct, defensible. No em dashes. No corporate language.*

---

We audited 7,372 claims made by four frontier LLMs against their source documents.

The model marketed as the premium reasoning option fabricated on 10.6% of them. The strongest model in the panel still fabricated on 5%. No prompt engineering fixed this. No model update fixed this.

This is Project Armour v0.4. Here is what it is and what it found.

**What it is**

A deterministic verification layer for AI-generated financial analysis. Zero LLMs in the audit loop. Given an earnings press release and an AI-generated summary or analysis, it returns a per-claim ledger: which source sentence backs each assertion, what arithmetic was checked, and whether the claim passes, fails, or has no source anchor at all.

It cannot fabricate an explanation because it cannot generate text. Where it makes errors, those errors are deterministic anchoring and classification failures, visible in the output.

**What the evaluation found**

Seven thousand three hundred and seventy-two audited claims. Thirty sector-diversified US large-cap earnings releases. Four frontier models, identical prompts.

| Model | Accuracy | Fabrication |
|---|---|---|
| GPT-5.5 Pro | 74.3% | 5.1% |
| OpenAI o3 | 71.5% | 5.3% |
| Claude Sonnet 4.6 | 59.6% | 8.5% |
| Claude Opus 4.7 (extended thinking) | 60.0% | 10.6% |

The OpenAI-vs-Anthropic accuracy and fabrication gaps are statistically robust at 95% confidence across both the full 203-pair panel and a balanced 13-ticker matched subset. The gap between the Opus and Sonnet fabrication rates is directional but not statistically robust at this sample size -- I want to be clear about what the data actually supports.

**The finding that matters for compliance**

A fabrication is not a paraphrase error. It is a specific number, entity, or event that does not exist in the source document. The model marketing this as a premium product describes it as better at reasoning. The evaluation data shows it fabricates at roughly twice the rate of the strongest model in the panel. The "use a better model" advice does not survive contact with this dataset.

**Try it in two commands**

```
pip install -e .
armour demo
```

No OpenAI key. No Anthropic key. The demo audits a bundled fictional earnings release against a bundled AI output and produces a per-claim HTML ledger showing all five verdict types the system generates.

**What this is for**

Boutique asset managers using AI-generated research without a model-risk function. Independent research firms where every note carries reputational exposure. Mid-tier compliance teams that face the same regulatory pressure as large banks but without the in-house ML capability.

The big vendors will build something like this eventually. They will build it to defend their data moat, not to give you a citable audit trail. There is a window.

**Inspect it yourself**

The evaluation is fully reproducible from committed artefacts. No API keys required:

```
python evaluation/reproduce_v04.py
python evaluation/bootstrap_ci.py
pytest
```

Repo, whitepaper, and committed evaluation evidence at: github.com/C-Murdoch/projectarmour

The whitepaper (WHITEPAPER.md) has the full methodology, per-task breakdown, failure-mode signatures, confidence intervals, and limitations section. I have been deliberate about stating what the data supports and what it does not.

Happy to discuss methodology, the evaluation design, or what the compliance use case actually looks like in practice.

---

*#FinancialAnalysis #Compliance #AIAudit #LLM #FinTech #ModelRisk*
