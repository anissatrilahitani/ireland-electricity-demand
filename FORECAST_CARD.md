# Forecast card: Ireland day-ahead electricity demand

## Purpose

Forecast the next Irish local day’s hourly system demand, and say when a planning team should review that forecast.

This is a portfolio exercise. It is not an operational forecast for EirGrid or for a data-centre campus.

## Selected method

- Model: histogram gradient boosting
- Target: Republic of Ireland hourly average system demand, MW
- Horizon: day-ahead
- Chosen on: July and August 2026, by lowest validation MAE
- Checked on: September to November 2026

## Inputs available before the forecast day

- local hour, weekday, month, weekend, and Irish public holiday
- demand at the same hour yesterday, two days ago, and last week
- average demand at the same hour over the previous seven days
- previous local day’s mean and peak demand
- previous-day Dublin Airport temperature, heating degrees, wind speed, and rainfall

Tomorrow’s actual weather is not an input.

## Test result

| Measure | Value |
| --- | --- |
| Test hours | 2,185 |
| MAE | 106.01 MW |
| RMSE | 143.25 MW |
| MAPE | 2.46% |
| Bias | -39.03 MW |
| Evening peak MAE, 17:00 to 19:00 | 130.81 MW |
| Last-week baseline MAE | 138.63 MW |

The model beat the last-week baseline. The negative bias means the forecast was low more often than it was high.

## Where the forecast is weaker

- 14:00 local time had the largest average miss, 180.8 MW. The weak stretch runs from 13:00 to 17:00.
- Tuesday MAE was 133.77 MW and Friday MAE was 131.77 MW.
- Hours after a previous day above 16 C had an MAE of 122.28 MW. Cold hours were not the worst band.
- The hardest test day was 23 October 2026, with an MAE of 271.27 MW.

## Limits

The series is national system demand. It does not separate data centres, households, or industry. Weather is one Dublin station. Wind and solar generation were unavailable from the dashboard during this build.
