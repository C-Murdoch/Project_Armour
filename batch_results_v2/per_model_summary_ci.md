# Project Armour v2 — Per-model results with bootstrap 95% CIs

_Cluster bootstrap by (model, ticker, task) cell, 5000 resamples, seed 20260506._

## Full panel (203 cells)

| Model | Pairs | Claims | Accuracy (95% CI) | Fail (95% CI) | Fabrication (95% CI) |
|-------|------:|------:|------------------:|--------------:|---------------------:|
| GPT-5.5 Pro | 29 | 742 | **74.3%** (69.4–78.6) | 8.2% (5.9–10.8) | 5.1% (3.5–6.9) |
| OpenAI o3 | 55 | 2038 | **71.5%** (68.1–74.7) | 11.0% (8.8–13.4) | 5.3% (3.9–6.9) |
| Claude Opus 4.7 | 59 | 2220 | **60.0%** (57.0–62.9) | 15.5% (12.8–18.3) | 10.6% (8.7–12.7) |
| Claude Sonnet 4.6 | 60 | 2372 | **59.6%** (56.9–62.3) | 20.5% (18.1–23.0) | 8.5% (6.7–10.4) |
