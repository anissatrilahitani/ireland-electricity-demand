-- EirGrid chart timestamps are UTC. Clock-change days keep 96 quarter-hours.
-- Weather from Met Eireann is also UTC, so the join does not need a clock shift.
-- Local Irish time is derived later for the evening peak and public holidays.

CREATE OR REPLACE TABLE quarter_hour AS
WITH demand AS (
    SELECT
        strptime(effective_time, '%d-%b-%Y %H:%M:%S') AS ts_utc,
        TRY_CAST(value AS DOUBLE) AS demand_mw
    FROM raw_demand
    WHERE region = 'ROI'
),
wind AS (
    SELECT
        strptime(effective_time, '%d-%b-%Y %H:%M:%S') AS ts_utc,
        TRY_CAST(value AS DOUBLE) AS wind_mw
    FROM raw_wind
    WHERE region = 'ROI'
),
solar AS (
    SELECT
        strptime(effective_time, '%d-%b-%Y %H:%M:%S') AS ts_utc,
        TRY_CAST(value AS DOUBLE) AS solar_mw
    FROM raw_solar
    WHERE region = 'ROI'
)
SELECT
    d.ts_utc,
    d.demand_mw,
    w.wind_mw,
    s.solar_mw
FROM demand d
LEFT JOIN wind w USING (ts_utc)
LEFT JOIN solar s USING (ts_utc)
WHERE d.ts_utc IS NOT NULL
  AND d.demand_mw IS NOT NULL
  AND d.demand_mw > 1000
  AND d.demand_mw < 8000;

CREATE OR REPLACE TABLE hourly_grid AS
SELECT
    date_trunc('hour', ts_utc) AS ts_utc,
    avg(demand_mw) AS demand_mw,
    avg(wind_mw) AS wind_mw,
    avg(solar_mw) AS solar_mw,
    count(*) AS intervals
FROM quarter_hour
GROUP BY 1
HAVING count(*) >= 3;

CREATE OR REPLACE TABLE hourly_weather AS
SELECT
    strptime(lower(date), '%d-%b-%Y %H:%M') AS ts_utc,
    TRY_CAST(temp AS DOUBLE) AS temp_c,
    TRY_CAST(wdsp AS DOUBLE) AS wind_speed_kt,
    TRY_CAST(rain AS DOUBLE) AS rain_mm,
    TRY_CAST(rhum AS DOUBLE) AS humidity_pct
FROM raw_weather
WHERE TRY_CAST(temp AS DOUBLE) IS NOT NULL
  AND TRY_CAST(temp AS DOUBLE) BETWEEN -20 AND 40;

CREATE OR REPLACE TABLE hourly AS
SELECT
    g.ts_utc,
    g.demand_mw,
    g.wind_mw,
    g.solar_mw,
    w.temp_c,
    w.wind_speed_kt,
    w.rain_mm,
    w.humidity_pct
FROM hourly_grid g
LEFT JOIN hourly_weather w USING (ts_utc)
ORDER BY g.ts_utc;

COPY hourly TO 'data/processed/hourly_demand.csv' (HEADER, DELIMITER ',');
