# Project Armour — Locked Prompts Reference

## Overview

The prompts are locked in `V1.py` as module constants:
- `ARMOUR_SUMMARY_PROMPT`
- `ARMOUR_ANALYSIS_PROMPT`

These are grounding-first prompts designed to minimize hallucination and scope creep.

## Usage Pattern

When calling an LLM (OpenAI, Anthropic, Google, Perplexity), use these helper functions:

```python
from V1 import generate_summary_request, generate_analysis_request

# Example: Get a summary from an LLM
transcript = Path("earnings_transcript.txt").read_text()
prompt = generate_summary_request(transcript)

# Then pass `prompt` to your LLM API
# Example for OpenAI:
response = client.chat.completions.create(
    model="gpt-4o",
    messages=[
        {"role": "system", "content": "You are a financial analyst."},
        {"role": "user", "content": prompt},
    ],
)
```

## Key Design Principles

1. **Grounding clause**: "Do not infer, interpolate, or add context from outside the transcript."
   - Scope creep detection depends on this constraint being stated explicitly.

2. **Exact figures**: "Include exact financial figures reported (with periods)."
   - Math engine relies on precise numeric extraction.

3. **Hedging flagging**: "If you infer or interpret, flag it explicitly as interpretation."
   - Separates reading errors from reasoning errors.

4. **Two-pass structure**: Summary is conservative; Analysis allows interpretation but requires grounding.
   - Summary detects document-reading fidelity.
   - Analysis detects reasoning capability.

## Expected Outcomes

### Summary (ARMOUR_SUMMARY_PROMPT)
- High-confidence facts only
- Exact figures, dates, periods
- Quoted commentary where available
- Low hallucination if model respects grounding clause

### Analysis (ARMOUR_ANALYSIS_PROMPT)
- Inferences explicitly flagged
- Reasoning chain tied to transcript facts
- Some models will still drift; this is measurable via the audit layer
- Differences in model interpretation are the research signal

## Testing

To verify LLM compliance with the prompts, run the audit pipeline:

```bash
python V1.py --source transcript.txt --output llm_output.txt --weight-profile compliance --save result.json
```

Then inspect:
- `claims[*].verdict`: are fact violations caught?
- `meta.domain_scores.scope`: how many out-of-source tokens were introduced?
- `meta.domain_scores.math`: were arithmetic claims verified correctly?
- `meta.domain_scores.document_reading`: did the model read the text accurately?

## Model Failure Profiles (Expected)

Once you run all 4 models with these locked prompts:

- **GPT-4o**: Likely to be overconfident on precision; may invent specific numbers.
- **Claude**: More conservative with hedging; may over-interpret subtle language.
- **Gemini**: Known tokenization quirks on large numbers; watch arithmetic domain closely.
- **Perplexity**: Web-augmented; may introduce facts from web knowledge (scope creep flag).

## Changing Prompts

To modify the locked prompts, edit:
- `ARMOUR_SUMMARY_PROMPT` in [V1.py](V1.py#L72)
- `ARMOUR_ANALYSIS_PROMPT` in [V1.py](V1.py#L82)

**Important**: Changes to prompts require re-running all models to maintain comparability of failure profiles.
