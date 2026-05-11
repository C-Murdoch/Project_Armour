# Cold Outreach Email Templates: Project Armour

*Three short, sharp variants for the three buyer personas. Each one leads with the finding, references the recipient's specific context, and asks for 15 minutes. No PDF attachment in the first email, link to the landing page so you can track engagement.*

---

## General principles for every email

1. **Subject line**: state the finding, not the product. Compliance officers receive 80 product pitches a week and zero of them open with a number.
2. **First line**: lead with the most contrarian thing in the data. If they don't read past the first line, they should still come away with one fact.
3. **Length**: <150 words. Aim for a phone-screen-length email.
4. **One ask**: 15-minute call. Not "let's talk" or "find time." A specific ask is easier to say yes to.
5. **No attachments**: link to the landing page. Attachments hit spam filters and you lose the open-tracking.
6. **Send Tuesday–Thursday, 7–9am their local time**: highest open rate, lowest competition with internal email.

---

## Template 1: Chief Compliance Officer at a boutique RIA ($500m–$10bn AUM)

**Subject:** *The flagship LLM fabricates 10.6% of claims. How is your firm signing off?*

---

Hi [First name],

We tested the four frontier LLMs (GPT-5.5 Pro, OpenAI o3, Claude Opus 4.7, Sonnet 4.6) on 30 large-cap earnings releases. 7,372 audited claims. The marketed flagship (Claude Opus 4.7, "extended thinking") posted a **10.6% fabrication rate**. Every fabricated claim is, by definition, an audit failure waiting to happen.

The standard fixes don't close this gap. LLM-as-a-judge shares the same priors as the model under test; errors are correlated. RAG grounds the input but doesn't constrain the output.

I built Project Armour as a deterministic verifier with no generative AI in the audit loop. Identical input gives an identical verdict, every time. It produces the per-claim ledger a compliance function actually needs to sign off.

I'm not selling anything yet. Looking for 15 minutes of pushback from a CCO at a firm using AI in research workflows before v0.5.

Worth a quarter-hour next week?

Cameron Murdoch
Murdoch Capital
[link to landing page]

---

## Template 2: Head of Research at an independent research firm

**Subject:** *Your AI-assisted notes have a per-claim audit trail problem*

---

Hi [First name],

If your team uses any LLM in research production, this is going to matter to you sooner than you'd like.

I just finished a 30-ticker, 7,372-claim audit of how the four frontier LLMs perform on US large-cap earnings releases. The headline: every model fabricates between 5% and 11% of its claims, and **summaries fabricate more than analyses**, meaning the short, precise note that goes to clients is the riskier artefact.

For a subscription research firm, every published note is a reputation event. "We trust the model" is not a defensible position with an institutional client who finds an invented number.

Project Armour is the deterministic verifier under those notes, a per-claim ledger showing which source sentence supports each assertion, scored by a fixed rubric, no LLM in the audit loop. The audit attaches to the note as a credential.

Open to 15 minutes? I'd value a research-firm perspective on the reviewer-console roadmap.

Cameron Murdoch
Murdoch Capital
[link to landing page]

---

## Template 3: Head of Model Risk / AI / Compliance at a mid-tier bank

**Subject:** *SR 11-7-style audit trail for LLM outputs, early data*

---

Hi [First name],

Your peers at the largest banks are building this in-house. Your peers at the smallest can't afford to. The middle tier needs a vendor answer that's actually defensible, not "use an LLM judge."

I've just published a v0.4 evaluation of four frontier LLMs against 30 large-cap earnings releases. 203 (model, ticker, task) pairs, 7,372 audited claims, 95% cluster-bootstrap CIs on every headline. The marketed flagship model (Claude Opus 4.7) fabricates on 10.6% of claims; the cleanest still fabricates on 5%.

Project Armour is the audit layer underneath: deterministic, no generative AI in the verification path. Identical input produces an identical verdict. It is precisely the kind of artefact the SR 11-7 model-risk frame is designed to consume.

Looking for 15 minutes with an MRM lead before locking the v0.5 surface. Specifically interested in your view on what the reviewer console needs to satisfy your governance committee.

Cameron Murdoch
Murdoch Capital
[link to landing page]

---

## Follow-up sequence (if no reply)

### Bump #1: 4 business days later

**Subject:** *re: [original subject]*

> Hi [First name], just bumping this in case it caught a busy week. The two-line version: marketed flagship LLM fabricates 10.6% of claims, no LLM-as-a-judge can detect it, and Project Armour is a deterministic alternative. 15 minutes, your call. Cameron.

### Bump #2: 7 business days after Bump #1

**Subject:** *closing the loop*

> Hi [First name], last note from me on this; happy to circle back later in the year if it's not the right moment. If there's someone else on your team better placed to look at deterministic LLM audit, I'd be grateful for the redirect. Cameron.

> Three tries, then move on. The list is long enough that you don't need to chase indefinitely. Mark "no response" → re-attempt in Q4.

---

## Personalisation requirements

Every email should have **at least one** real personalisation token before sending, not just `{{first_name}}`. Examples that work:

- "I noticed [Firm] published a thought piece on AI workflows last quarter, this would change one paragraph."
- "Saw you spoke at the [conference] panel on AI governance. The fabrication-by-model breakdown is the kind of data that panel could not produce."
- "Your team's [specific recent paper / hire / product] suggests this is on your roadmap."

Tools to find these in 30 seconds per recipient:
- LinkedIn (recent posts + activity)
- Their firm's website (insights / news section)
- Google: `"[firm name]" AI compliance 2026`

If you can't find a hook in 60 seconds, the recipient probably isn't a fit. Skip and move on.

---

## What good looks like in week one

- 30 emails sent.
- 8–12 opens (~30% open rate is normal for personalised B2B cold).
- 2–4 replies.
- 1 booked walkthrough.
- 0 wins yet.

That's the funnel. Don't lose nerve at "0 wins", the first sale at this ACV class typically lands between meeting #4 and meeting #8 with a single buyer. Get the meetings on the calendar; the rest is iteration.
