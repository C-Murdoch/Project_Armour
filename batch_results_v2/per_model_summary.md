# Project Armour v2 — Per-model results

Coverage: 203 (ticker, task) pairs · 7372 audited claims.

## Headline accuracy (compliance profile)

| Model | Pairs | Claims | Accuracy | Fail | Fabrication | Review | Mean overall |
|-------|------:|------:|---------:|-----:|------------:|-------:|-------------:|
| GPT-5.5 Pro | 29 | 742 | **74.3%** | 8.2% | 5.1% | 12.4% | 78.3% |
| OpenAI o3 | 55 | 2038 | **71.5%** | 11.0% | 5.3% | 12.2% | 73.8% |
| Claude Opus 4.7 | 59 | 2220 | **60.0%** | 15.5% | 10.6% | 13.9% | 69.8% |
| Claude Sonnet 4.6 | 60 | 2372 | **59.6%** | 20.5% | 8.5% | 11.4% | 66.8% |

## By task

| Model | Task | Claims | OK | Fail | Fabrication | Review | Accuracy |
|-------|------|------:|---:|-----:|------------:|-------:|---------:|
| Claude Sonnet 4.6 | analysis | 1018 | 616 | 157 | 51 | 194 | 60.5% |
| Claude Sonnet 4.6 | summary | 1354 | 798 | 330 | 150 | 76 | 58.9% |
| GPT-5.5 Pro | analysis | 390 | 291 | 27 | 9 | 63 | 74.6% |
| GPT-5.5 Pro | summary | 352 | 260 | 34 | 29 | 29 | 73.9% |
| OpenAI o3 | analysis | 947 | 698 | 54 | 27 | 168 | 73.7% |
| OpenAI o3 | summary | 1091 | 759 | 170 | 81 | 81 | 69.6% |
| Claude Opus 4.7 | analysis | 1071 | 639 | 88 | 109 | 235 | 59.7% |
| Claude Opus 4.7 | summary | 1149 | 693 | 257 | 126 | 73 | 60.3% |
