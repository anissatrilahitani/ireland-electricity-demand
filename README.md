# Ireland Electricity Demand Forecast

Data science portfolio project for energy, infrastructure, and operations roles.

The project forecasts tomorrow’s hourly electricity demand in Ireland, compares that forecast with simple planning baselines, and shows where a planning team should not trust the raw number.

## Business question

How accurately can tomorrow’s hourly electricity demand in Ireland be forecast, and when should a planning team review that forecast?

## Why this matters

In 2025, CSO metered data-centre electricity was 7,662 GWh, 23.2% of metered consumption. Large employers in Ireland therefore care about national demand, even when the published series is system demand rather than one campus.

## Data

| Source | Use |
| --- | --- |
| EirGrid Smart Grid Dashboard, Republic of Ireland system demand | Target series, 15-minute MW, aggregated to hourly averages |
| Met Éireann hourly observations, Dublin Airport | Previous-day temperature, wind speed, and rainfall |
| CSO MEC02 | Annual data-centre context only |

The demand file covers 1 December 2023 to 30 November 2026. December 2026 is left out because the Dublin Airport hourly file currently ends on 1 December 2026.

EirGrid timestamps are UTC. Clock-change days keep 96 quarter-hours. Charts and weekday features use Irish local time.

Supported by EirGrid Group Data.

## Method

1. Download demand with `scripts/download_data.py`. If a monthly pull skips the first day of a month, `scripts/backfill_demand.py` fills those days.
2. Clean and join the series in DuckDB with `sql/01_schema.sql` and `sql/02_clean.sql`.
3. Build a day-ahead feature set. Each hour of the next local day may use only earlier demand and yesterday’s weather. Tomorrow’s actual temperature is not used.
4. Compare four methods:
   - same hour yesterday
   - same hour last week
   - the average of those two
   - histogram gradient boosting
5. Choose the method on July and August 2026. Report September to November 2026, which was not used for that choice.

## Result

Gradient boosting is the selected method.

On the later test period:

| Method | MAE | MAPE | Evening peak MAE |
| --- | --- | --- | --- |
| Same hour last week | 138.63 MW | 3.19% | 163.92 MW |
| Gradient boosting | 106.01 MW | 2.46% | 130.81 MW |

The model reduced average error by 23.5% against last week’s demand. It is still not safe as a capacity ceiling. On the test period it sat below actual demand in 64.8% of hours, and the evening peak was 58.6 MW low on average.

The shareable briefing is `memo/ireland-electricity-demand-briefing.pdf`.

## Run

```powershell
python scripts/download_data.py
python scripts/backfill_demand.py
python scripts/build_forecast.py
python -m uvicorn app.main:app --host 127.0.0.1 --port 8766
```

Open `http://127.0.0.1:8766/`.

Raw downloads stay local. The cleaned hourly file, model, and evaluation outputs are produced by the build script.

## Limits

- The target is national system demand, not one data centre or factory.
- The forecast uses yesterday’s observed weather. A live desk would use a weather forecast for tomorrow.
- EirGrid wind and solar generation were not included in this run because those dashboard feeds were unavailable during download.
- A lower error than last week is useful for planning. It does not remove the need for a peak margin.
