# Matched 13-ticker subset

Tickers with all 4 models × 2 tasks present: **AAPL, ABBV, AMD, AMZN, AVGO, BA, BAC, BLK, CAT, COST, CVX, GOOGL, GS** (13 tickers, 104 cells).

## Matched subset (apples-to-apples)

| Model | Pairs | Claims | Accuracy (95% CI) | Fail (95% CI) | Fabrication (95% CI) |
|-------|------:|------:|------------------:|--------------:|---------------------:|
| GPT-5.5 Pro | 26 | 662 | **76.1%** (72.5–79.9) | 7.3% (5.2–9.3) | 5.0% (3.3–6.9) |
| OpenAI o3 | 26 | 1006 | **75.5%** (70.8–79.7) | 10.6% (7.6–14.1) | 4.9% (2.8–7.3) |
| Claude Opus 4.7 | 26 | 950 | **63.8%** (59.9–67.5) | 16.1% (12.6–19.6) | 8.4% (6.2–10.9) |
| Claude Sonnet 4.6 | 26 | 969 | **62.3%** (57.7–66.3) | 21.3% (17.4–25.3) | 7.4% (4.8–10.5) |
