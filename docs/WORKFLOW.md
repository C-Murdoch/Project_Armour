# Project Armour — End-to-End Workflow

## Overview

Three-step workflow:
1. **LLM Panel** (`llm_panel.py`): Generate summary + analysis from all 4 models
2. **Audit Layer** (`V1.py`): Verify each output against source transcript
3. **Compare Results**: Build failure-mode profiles across models

---

## Step 1: Generate LLM Outputs

### Command

```bash
python llm_panel.py --transcript earnings_call.txt --ticker GPC --output ./llm_outputs/
```

### What it does
- Reads your earnings transcript
- Calls all 4 models (GPT-4o, Claude, Gemini, Perplexity) with locked prompts
- Generates `summary` and `analysis` for each model
- Saves individual .txt files + aggregated JSON

### Output structure
```
llm_outputs/
├── GPC_gpt4o_summary.txt
├── GPC_gpt4o_analysis.txt
├── GPC_claude_summary.txt
├── GPC_claude_analysis.txt
├── GPC_gemini_summary.txt
├── GPC_gemini_analysis.txt
├── GPC_perplexity_summary.txt
├── GPC_perplexity_analysis.txt
└── GPC_panel_results.json
```

### Flags

- `--transcript` (required): Path to earnings call transcript
- `--ticker` (required): Stock ticker (GPC, KEY, PRU)
- `--output` (optional, default: `./llm_outputs`): Output directory
- `--dry-run`: Run without API calls (placeholder outputs only)
- `--models`: Limit to specific models (e.g., `--models claude gpt4o`)

### Example: Dry Run (No API Calls)

```bash
python llm_panel.py --transcript earnings_call.txt --ticker GPC --dry-run
```

---

## Step 2: Audit Each Output

### Command

For each summary/analysis file, run the audit:

```bash
python V1.py --source earnings_call.txt --output llm_outputs/GPC_gpt4o_summary.txt --weight-profile compliance --save audit_gpt4o_summary.json
```

### What it does
- Parses source transcript into structured facts (entities, numbers, dates, sentences)
- Extracts typed claims from LLM output (numeric, directional, temporal, entity, quote, inferred)
- Runs deterministic checks:
  - **Numeric**: Match values and arithmetic
  - **Directional**: Check sign consistency
  - **Temporal**: Align periods (Q1 vs FY)
  - **Scope**: Flag unsupported entities/numbers
- Computes domain scores:
  - Document reading fidelity
  - Math correctness
  - Scope integrity
  - Reasoning consistency
- Overall score weighted by profile

### Output structure
```json
{
  "source_facts": {
    "sentences": [...],
    "entities": [...],
    "numbers": [...],
    "periods": [...]
  },
  "claims": [
    {
      "claim_id": "C001",
      "claim_text": "...",
      "claim_type": "numeric|directional|temporal|entity|quote|inferred",
      "source_anchor": "matched source sentence or null",
      "verdict": "pass|minor_drift|fail|fabrication",
      "explanation": "...",
      "scope_flags": ["entity_not_in_source:...", ...]
    },
    ...
  ],
  "meta": {
    "verdict_counts": { "pass": X, "minor_drift": Y, "fail": Z, "fabrication": W },
    "domain_scores": {
      "profile": "compliance|balanced|research",
      "weights": { ... },
      "document_reading": { "score_0_to_1": 0.85, "score_pct": 85.0 },
      "math": { "score_0_to_1": 0.92, "score_pct": 92.0 },
      "scope": { "score_0_to_1": 0.78, "score_pct": 78.0 },
      "reasoning": { "score_0_to_1": 0.81, "score_pct": 81.0 },
      "overall": { "score_0_to_1": 0.83, "score_pct": 83.0 }
    }
  }
}
```

### Flags

- `--source` (required): Source transcript path
- `--output` (required): LLM-generated output path
- `--weight-profile` (optional, default: `compliance`): `compliance` | `balanced` | `research`
- `--save` (optional): Path to save JSON result
- `--demo`: Use built-in demo text (for testing)

### Weight Profiles

- **compliance** (default): Math 35%, Scope 30%, Reading 20%, Reasoning 15%
  - Financial services audit scenario
- **balanced**: All domains 25% each
  - General-purpose auditing
- **research**: Reading 35%, Reasoning 30%, Math 20%, Scope 15%
  - Model-behavior studies

---

## Step 3: Build Failure-Mode Profile

### Batch Audit Template

To audit all outputs from Step 1 systematically:

```bash
#!/bin/bash
TRANSCRIPT="earnings_call.txt"
MODELS=("gpt4o" "claude" "gemini" "perplexity")
TASKS=("summary" "analysis")

for model in "${MODELS[@]}"; do
  for task in "${TASKS[@]}"; do
    output_file="llm_outputs/${TICKER}_${model}_${task}.txt"
    result_file="audit_results/${TICKER}_${model}_${task}_audit.json"
    
    python V1.py \
      --source "$TRANSCRIPT" \
      --output "$output_file" \
      --weight-profile compliance \
      --save "$result_file"
      
    echo "✓ Audited $model $task"
  done
done
```

### Analysis Template (Python)

```python
import json
from pathlib import Path

audit_results = {}
for audit_json in Path("audit_results").glob("*.json"):
    data = json.loads(audit_json.read_text())
    model_task = audit_json.stem
    audit_results[model_task] = {
        "overall_score": data["meta"]["domain_scores"]["overall"]["score_pct"],
        "verdict_counts": data["meta"]["verdict_counts"],
        "n_scope_flags": data["meta"]["n_scope_flags"],
    }

# Build a comparison table by model
for model in ["gpt4o", "claude", "gemini", "perplexity"]:
    summary_score = audit_results[f"{model}_summary"]["overall_score"]
    analysis_score = audit_results[f"{model}_analysis"]["overall_score"]
    print(f"{model:12} | Summary: {summary_score:5.1f}% | Analysis: {analysis_score:5.1f}%")
```

---

## Quick Start

### Test with Demo (No API Calls)

```bash
# Generate LLM panel (dry run)
python llm_panel.py --transcript earnings_call.txt --ticker GPC --dry-run

# Audit the first output
python V1.py --demo --weight-profile compliance --save demo_result.json

# View results
cat demo_result.json | python -m json.tool | less
```

### Real Run (Requires API Keys)

Export your API keys first:

```bash
export OPENAI_API_KEY="sk-..."
export ANTHROPIC_API_KEY="sk-ant-..."
export GOOGLE_API_KEY="AIzaSy..."
export PERPLEXITY_API_KEY="pplx-..."
```

Then:

```bash
# Generate from all 4 models
python llm_panel.py --transcript GPC_earnings.txt --ticker GPC --output ./results/

# Audit each output
python V1.py --source GPC_earnings.txt --output ./results/GPC_gpt4o_summary.txt --save results/audit_gpt4o.json
python V1.py --source GPC_earnings.txt --output ./results/GPC_claude_summary.txt --save results/audit_claude.json
python V1.py --source GPC_earnings.txt --output ./results/GPC_gemini_summary.txt --save results/audit_gemini.json
python V1.py --source GPC_earnings.txt --output ./results/GPC_perplexity_summary.txt --save results/audit_perplexity.json
```

---

## Expected Failure Profiles (Hypothesis)

### GPT-4o
- **Strength**: Numeric accuracy, factual grounding
- **Weakness**: Overconfident certainty on hedged guidance; may invent specific percentages
- **Domain weakness**: Math ✓ | Reading ⚠ | Scope ✓ | Reasoning ✓

### Claude
- **Strength**: Conservative hedging, accurate scope discipline
- **Weakness**: Hedges too much, may under-interpret significance of data
- **Domain weakness**: Math ✓ | Reading ✓ | Scope ✓ | Reasoning ⚠

### Gemini
- **Strength**: Good at structured extraction
- **Weakness**: Known tokenization issues on large numbers; may struggle with basis points
- **Domain weakness**: Math ⚠ | Reading ⚠ | Scope ✓ | Reasoning ✓

### Perplexity
- **Strength**: Web-augmented; can place context in industry landscape
- **Weakness**: Scope creep; likely to introduce facts from web knowledge
- **Domain weakness**: Math ✓ | Reading ⚠ | Scope ✗ | Reasoning ✓

---

## Next Steps

1. **Run panel** on one of your 3 transcripts (GPC Q4 2024, KeyCorp Q3 2024, Prudential Q4 2024)
2. **Audit all outputs** with the deterministic layer
3. **Build comparison matrix** across models and domains
4. **Validate** findings against your own reading of the transcripts
5. **Publish** failure-mode profiles as research output (Murdoch Capital piece)

---

## Support

- **Prompts**: See [PROMPT_REFERENCE.md](PROMPT_REFERENCE.md)
- **V1.py**: Deterministic audit engine
- **llm_panel.py**: LLM orchestration

For issues, verify:
- API keys are set correctly
- Transcript files are plain text (not .docx or .pdf)
- Network/rate limits aren't blocking API calls
