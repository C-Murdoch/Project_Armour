# LinkedIn Launch Content: Project Armour v0.4

*Post in the order below. Day 1: Post #1. Day 3–4: Post #2 (the methodology follow-up). Optional Day 7: Post #3 (the "what we'd build next" prompt).*

---

## Post #1: The launch (Day 1)

**Length:** ~310 words. Designed to be screenshot-shareable, with a real product-launch arc: hook → tension → product reveal → demonstration → CTA. The first three lines are everything, they're what shows in the feed before "see more."

The strongest CTA here is the free-audit offer in #2. It is a real lead magnet, compliance officers receive zero offers that show value before the pitch. Sending one source document costs them nothing and gets them a per-claim ledger back, which is a working product demo disguised as a gift. Expect this to drive 3–5× more DMs than a generic "would love feedback" ask.

---

I just spent two months auditing the four frontier LLMs.

The "premium" reasoning model (Claude Opus 4.7, the marketed flagship) fabricates **10.6% of its claims**.

That is not a typo. The top-tier model invented one in ten facts about companies like Apple, Goldman, Microsoft, and Pfizer.

7,372 claims audited. 30 large-cap earnings releases. Zero LLMs in the audit loop.

Here's the full panel:

→ Claude Opus 4.7 ("extended thinking"): **10.6%** fabrication
→ Claude Sonnet 4.6: 8.5%
→ OpenAI o3: 5.3%
→ GPT-5.5 Pro: 5.1%

A *fabrication* is a claim with no traceable anchor in the source. Every one is, by definition, an audit failure waiting to happen.

The standard fixes don't close this gap.

"Use a smarter model" doesn't work, reasoning models editorialise *more*, not less.

"Use an LLM as a judge" doesn't work, the judge shares the same priors as the model under test. It agrees with the wrong answer.

So I built Project Armour.

A deterministic verifier for AI-generated financial analysis. No generative AI in the audit loop. Regex extraction, arithmetic recompute, period alignment, scope fingerprinting, embedding anchoring. Cannot hallucinate by construction.

You give it a source document and an LLM output. It returns a per-claim ledger: which source sentence supports each assertion, scored against a fixed rubric. The audit trail a compliance officer can actually sign.

Today the v0.4 evaluation and whitepaper are public. Methodology, 95% bootstrap CIs, and per-ticker results all in the paper, link in the first comment.

If you run AI in research, compliance, or model risk and want to see Armour on something real: send me one source document and the LLM summary you'd put through it. I'll send the per-claim ledger back within 48 hours. No fee, no follow-up pitch.

- Cameron Murdoch, Murdoch Capital

\#ModelRisk \#AI \#Compliance \#FinTech

---

**First comment** *(post yourself, immediately after, so the link is at the top of the comment stack and gets the click-through)*:

> Whitepaper + per-claim audit data: [landing page URL]
>
> Reproduce the full evaluation: scripts and source documents linked from the whitepaper. Free, open methodology.
>
> If you'd rather DM than comment, my inbox is open.

---

## Post #2: The methodology follow-up (Day 3–4)

**Length:** ~250 words. Catches people who saw Post #1 and the people who didn't. Doubles down on credibility.

---

A few people asked how Project Armour can audit an LLM without using another LLM. Fair question. The whole field has been told that LLM-as-a-judge is the answer.

It isn't. Here's why.

A judge LLM shares training distribution with the model under test. Same priors, same blind spots, same characteristic failures. When the model under test gets a number wrong, the judge "agrees", at exactly the rate it would have produced the same wrong number itself. Errors aren't independent. The system is circular.

Armour is built to a single hard constraint: **no generative AI in the audit loop.**

What that means in practice:

→ **Source parsing**: spaCy NER + regex extraction → structured fact store (entities, numbers, periods, table values)
→ **Claim extraction**: every sentence in the LLM output classified by *type* (numeric, temporal, directional, quote, entity, inferred) and by *origin* (restatement, derived, inference, fabrication)
→ **Anchoring**: token-set Jaccard with embedding fallback (MiniLM, *not* generative)
→ **Per-claim checks**: numeric tolerance, arithmetic recompute, period alignment, direction sign-check, scope fingerprint, source presence
→ **Verdict ladder**: 7 graduated outcomes from `pass` to `fabrication`, not a binary

Identical input → identical verdict, deterministically. The system cannot hallucinate, because it cannot generate.

That's the thing a compliance officer can sign on. "We used a smarter LLM" is not an audit trail. "Here is the source sentence that supports each claim, and the arithmetic that derives it, scored against a fixed rubric" is.

Full methodology in the whitepaper. Code is open for inspection.

\#AIaudit \#LLM \#ModelRisk

---

## Post #3: Optional engagement post (Day 7)

**Length:** ~150 words. Drives DMs and engagement once the dust settles.

---

Project Armour update, week one numbers since launch:

- [X] views on the whitepaper
- [Y] downloads
- [Z] DMs from compliance and MRM leads at firms ranging from $1bn to $25bn AUM

The most interesting question I've been asked: *"Will you re-run this when GPT-6 / Opus 5 ships?"*

Answer: yes, automatically. The whole point of a deterministic verifier is that it produces the same kind of result on every run, on every model. A monthly audit panel run is roughly 5 hours of compute on a laptop and ~£40 of API spend. Cheaper than one wrong-number audit failure.

If you want to send an LLM output through the auditor and see what it flags, happy to run it for you in the next 48 hours. DM the source document and the model output, get the per-claim ledger back.

\#ModelRisk \#AI \#Compliance

---

## X / Twitter version (optional, short-form)

```
The "premium" reasoning model fabricates more than the cheaper ones.

7,372 claims · 30 large-cap earnings releases · 4 frontier LLMs · zero LLMs in the audit loop:

- Claude Opus 4.7 (flagship): 10.6% fabrication
- Sonnet 4.6: 8.5%
- OpenAI o3: 5.3%
- GPT-5.5 Pro: 5.1%

"Use a better model" is wrong.

🧵 ↓
```

Then thread out the same three findings as Post #1, one per tweet.

---

## Posting checklist

- [ ] Whitepaper PDF uploaded somewhere with a public link (GitHub, Substack, your own site)
- [ ] Landing page live (see `02_landing_page.html`)
- [ ] Profile updated: bio mentions Project Armour, banner image references it
- [ ] Pinned post: the launch post itself once it has traction
- [ ] First 5–10 likes / comments queued from people you know, LinkedIn algo weights early engagement very heavily
- [ ] Tag 1–2 well-known people in complianc