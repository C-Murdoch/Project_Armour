# Project Armour v0.4 - Headline model statistics

Reproduced from 203 committed audit artefacts (203 ticker-model-task pairs, 7372 claims).

Metric definitions: accuracy = (pass + derived_pass + minor_drift) / total.
Fabrication = claims with no traceable anchor in the source document.

| Model | Pairs | Claims | Accuracy | Fabrication | Fail |
|-------|------:|------:|---------:|------------:|-----:|
| GPT-5.5 Pro | 29 | 742 | **74.3%** | 5.1% | 8.2% |
| OpenAI o3 | 55 | 2038 | **71.5%** | 5.3% | 11.0% |
| Claude Opus 4.7 | 59 | 2220 | **60.0%** | 10.6% | 15.5% |
| Claude Sonnet 4.6 | 60 | 2372 | **59.6%** | 8.5% | 20.5% |
