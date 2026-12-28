# Decision memo: how to use the day-ahead demand forecast

**To:** Energy planning reviewer  
**From:** Anissa Tri Lahitani  
**Subject:** Day-ahead forecast for Ireland system demand

## Decision

Use the gradient boosting forecast for tomorrow’s hourly demand shape. Do not use the raw forecast as a capacity ceiling.

On the later test period, September to November 2026, the model’s average miss was **106.01 MW**, or **2.46%**. The same-hour-last-week baseline missed by **138.63 MW**. The model is the better planning tool. It still sat below actual demand in **64.8%** of test hours.

## Why this method

The method was chosen on July and August 2026, before the test period was scored.

| Method | Validation MAE | Test MAE |
| --- | --- | --- |
| Same hour yesterday | 163.23 MW | 195.44 MW |
| Same hour last week | 130.61 MW | 138.63 MW |
| Average of yesterday and last week | 117.92 MW | 136.09 MW |
| Gradient boosting | 88.51 MW | 106.01 MW |

Gradient boosting was best on both periods. The gain against last week on the test period was 23.5%.

## What a planner should review

The average error hides the hours that matter for capacity.

- From 13:00 to 17:00 the misses were largest. At 14:00 the average miss was 180.8 MW.
- During 17:00 to 19:00, the forecast was 58.6 MW low on average, and it was below actual demand in 71.1% of those hours.
- Tuesday and Friday were the hardest weekdays, with MAE of 133.77 MW and 131.77 MW.
- Cold weather was not the main failure. Hours after a previous day at 4 C or colder missed by 101.12 MW, close to the overall test error.

The practical rule is: take the model forecast, review Tuesday and Friday, and keep a margin above the forecast when the decision is about the afternoon and evening peak.

## Context

CSO figures for 2025 put data-centre electricity at 7,662 GWh, 23.2% of metered consumption, up from 2,489 GWh in 2019. That is why national demand forecasting is relevant to large employers in Ireland. This model still forecasts the whole system, not one site.

## Limits

The forecast uses yesterday’s Dublin Airport weather, not a weather forecast for tomorrow. Wind and solar generation from EirGrid were not available during download, so they are not in the model. The hardest test day, 23 October 2026, missed by 271 MW on average. A planning margin is still required.
