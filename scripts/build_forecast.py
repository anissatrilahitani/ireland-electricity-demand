"""Build a day-ahead Ireland demand forecast and evaluate it on a later period."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import duckdb
import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.inspection import permutation_importance
from sklearn.metrics import mean_absolute_error, mean_squared_error

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
OUTPUTS = ROOT / "outputs"
MODELS = ROOT / "models"

TRAIN_END = date(2026, 6, 30)
VALID_END = date(2026, 8, 31)
TEST_END = date(2026, 11, 30)

# Statutory dates plus the weekday substitute when the holiday falls on a weekend.
HOLIDAYS = {
    date(2023, 12, 25),
    date(2023, 12, 26),
    date(2023, 12, 27),
    date(2024, 1, 1),
    date(2024, 2, 5),
    date(2024, 3, 17),
    date(2024, 3, 18),
    date(2024, 4, 1),
    date(2024, 5, 6),
    date(2024, 6, 3),
    date(2024, 8, 5),
    date(2024, 10, 28),
    date(2024, 12, 25),
    date(2024, 12, 26),
    date(2025, 1, 1),
    date(2025, 2, 3),
    date(2025, 3, 17),
    date(2025, 4, 21),
    date(2025, 5, 5),
    date(2025, 6, 2),
    date(2025, 8, 4),
    date(2025, 10, 27),
    date(2025, 12, 25),
    date(2025, 12, 26),
    date(2025, 12, 29),
    date(2026, 1, 1),
    date(2026, 2, 2),
    date(2026, 3, 17),
    date(2026, 4, 6),
    date(2026, 5, 4),
    date(2026, 6, 1),
    date(2026, 8, 3),
    date(2026, 10, 26),
    date(2026, 12, 25),
    date(2026, 12, 26),
    date(2026, 12, 28),
}

FEATURES = [
    "local_hour",
    "local_dow",
    "month",
    "is_weekend",
    "is_holiday",
    "demand_lag_24",
    "demand_lag_48",
    "demand_lag_168",
    "demand_same_hour_7d",
    "prev_day_mean",
    "prev_day_peak",
    "temp_lag_24",
    "heating_degrees",
    "wind_speed_lag_24",
    "rain_lag_24",
]


def run_sql() -> None:
    PROCESSED.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(PROCESSED / "ireland_electricity.duckdb"))
    for name in ("01_schema.sql", "02_clean.sql"):
        sql = (ROOT / "sql" / name).read_text(encoding="utf-8")
        con.execute(sql)
    coverage = con.execute(
        """
        SELECT
            count(*) AS hours,
            min(ts_utc) AS start_utc,
            max(ts_utc) AS end_utc,
            avg(demand_mw) AS mean_demand_mw,
            sum(CASE WHEN temp_c IS NULL THEN 1 ELSE 0 END) AS hours_missing_weather,
            sum(CASE WHEN wind_mw IS NULL THEN 1 ELSE 0 END) AS hours_missing_wind
        FROM hourly
        """
    ).fetchdf()
    con.close()
    print(coverage.to_string(index=False), flush=True)


def load_hourly() -> pd.DataFrame:
    frame = pd.read_csv(PROCESSED / "hourly_demand.csv")
    frame["ts_utc"] = pd.to_datetime(frame["ts_utc"], utc=True)
    frame = frame.sort_values("ts_utc").drop_duplicates("ts_utc")
    full_index = pd.date_range(frame["ts_utc"].min(), frame["ts_utc"].max(), freq="h", tz="UTC")
    frame = frame.set_index("ts_utc").reindex(full_index)
    frame.index.name = "ts_utc"
    frame = frame.reset_index()
    frame["ts_local"] = frame["ts_utc"].dt.tz_convert("Europe/Dublin")
    frame["local_date"] = frame["ts_local"].dt.date
    frame["local_hour"] = frame["ts_local"].dt.hour
    frame["local_dow"] = frame["ts_local"].dt.dayofweek
    frame["month"] = frame["ts_local"].dt.month
    frame["is_weekend"] = (frame["local_dow"] >= 5).astype(int)
    frame["is_holiday"] = frame["local_date"].isin(HOLIDAYS).astype(int)
    return frame


def add_features(frame: pd.DataFrame) -> pd.DataFrame:
    indexed = frame.set_index("ts_utc")
    out = frame.copy()
    out["demand_lag_24"] = indexed["demand_mw"].shift(24).to_numpy()
    out["demand_lag_48"] = indexed["demand_mw"].shift(48).to_numpy()
    out["demand_lag_168"] = indexed["demand_mw"].shift(168).to_numpy()
    lag_cols = []
    for days in range(1, 8):
        col = f"same_hour_lag_{days}"
        out[col] = indexed["demand_mw"].shift(24 * days).to_numpy()
        lag_cols.append(col)
    out["demand_same_hour_7d"] = out[lag_cols].mean(axis=1)
    out["temp_lag_24"] = indexed["temp_c"].shift(24).to_numpy()
    out["wind_speed_lag_24"] = indexed["wind_speed_kt"].shift(24).to_numpy()
    out["rain_lag_24"] = indexed["rain_mm"].shift(24).to_numpy()
    out["wind_mw_lag_24"] = indexed["wind_mw"].shift(24).to_numpy()
    out["solar_mw_lag_24"] = indexed["solar_mw"].shift(24).to_numpy()
    out["heating_degrees"] = (15.5 - out["temp_lag_24"]).clip(lower=0)

    daily = (
        out.dropna(subset=["demand_mw"])
        .groupby("local_date", as_index=False)
        .agg(day_mean=("demand_mw", "mean"), day_peak=("demand_mw", "max"))
    )
    daily["prev_date"] = daily["local_date"]
    prev = daily.rename(columns={"day_mean": "prev_day_mean", "day_peak": "prev_day_peak"})
    out["prev_local_date"] = out["local_date"].map(lambda value: value.fromordinal(value.toordinal() - 1))
    out = out.merge(
        prev[["prev_date", "prev_day_mean", "prev_day_peak"]],
        left_on="prev_local_date",
        right_on="prev_date",
        how="left",
    )
    out["baseline_yesterday"] = out["demand_lag_24"]
    out["baseline_last_week"] = out["demand_lag_168"]
    out["baseline_blend"] = 0.5 * out["demand_lag_24"] + 0.5 * out["demand_lag_168"]
    return out.drop(columns=lag_cols + ["prev_date", "prev_local_date"])


def split_name(local_day: date) -> str:
    if local_day <= TRAIN_END:
        return "train"
    if local_day <= VALID_END:
        return "validation"
    if local_day <= TEST_END:
        return "test"
    return "hold"


def metrics(actual: pd.Series, predicted: pd.Series) -> dict:
    mask = actual.notna() & predicted.notna()
    y = actual[mask]
    p = predicted[mask]
    err = p - y
    return {
        "hours": int(mask.sum()),
        "mae_mw": round(float(mean_absolute_error(y, p)), 2),
        "rmse_mw": round(float(np.sqrt(mean_squared_error(y, p))), 2),
        "mape_pct": round(float(np.mean(np.abs(err) / y) * 100), 2),
        "bias_mw": round(float(err.mean()), 2),
    }


def peak_mae(frame: pd.DataFrame, predicted: pd.Series) -> float:
    peak = frame["local_hour"].isin([17, 18, 19])
    return round(float(mean_absolute_error(frame.loc[peak, "demand_mw"], predicted.loc[peak])), 2)


def band_table(frame: pd.DataFrame, predicted: pd.Series, column: str, bins: list, labels: list[str]) -> list[dict]:
    work = frame.copy()
    work["predicted"] = predicted
    work["band"] = pd.cut(work[column], bins=bins, labels=labels, include_lowest=True)
    rows = []
    for label, group in work.groupby("band", observed=True):
        rows.append(
            {
                "band": str(label),
                "hours": int(len(group)),
                "mae_mw": round(float(mean_absolute_error(group["demand_mw"], group["predicted"])), 2),
            }
        )
    return rows


def group_mae(frame: pd.DataFrame, predicted: pd.Series, column: str) -> list[dict]:
    work = frame.copy()
    work["predicted"] = predicted
    rows = []
    for key, group in work.groupby(column):
        rows.append(
            {
                column: int(key) if isinstance(key, (int, np.integer)) else str(key),
                "hours": int(len(group)),
                "mae_mw": round(float(mean_absolute_error(group["demand_mw"], group["predicted"])), 2),
                "mean_demand_mw": round(float(group["demand_mw"].mean()), 1),
            }
        )
    return rows


def data_centre_context() -> dict:
    raw = pd.read_csv(ROOT / "data" / "raw" / "mec02_electricity.csv")
    raw["VALUE"] = pd.to_numeric(raw["VALUE"], errors="coerce")
    latest_year = "2025"
    year = raw[raw["Quarter"].str.startswith(latest_year)]
    totals = year.groupby("Electricity Consumption")["VALUE"].sum()
    all_gwh = float(totals.get("All metered electricity consumption", np.nan))
    dc_gwh = float(totals.get("Data centres", np.nan))
    earlier = raw[raw["Quarter"].str.startswith("2019")].groupby("Electricity Consumption")["VALUE"].sum()
    return {
        "source": "CSO MEC02 Metered Electricity Consumption",
        "year": 2025,
        "data_centre_gwh": round(dc_gwh, 1),
        "all_metered_gwh": round(all_gwh, 1),
        "data_centre_share_pct": round(dc_gwh / all_gwh * 100, 1),
        "data_centre_gwh_2019": round(float(earlier.get("Data centres", np.nan)), 1),
        "note": "These annual figures are context. The forecast target is national system demand, not data-centre load on its own.",
    }


def main() -> None:
    OUTPUTS.mkdir(parents=True, exist_ok=True)
    MODELS.mkdir(parents=True, exist_ok=True)
    run_sql()
    frame = add_features(load_hourly())
    frame["split"] = frame["local_date"].map(split_name)
    model_frame = frame.dropna(subset=FEATURES + ["demand_mw"]).copy()
    model_frame = model_frame[model_frame["split"].isin(["train", "validation", "test"])]

    train = model_frame[model_frame["split"] == "train"]
    valid = model_frame[model_frame["split"] == "validation"]
    test = model_frame[model_frame["split"] == "test"]

    model = HistGradientBoostingRegressor(
        max_depth=6,
        learning_rate=0.06,
        max_iter=350,
        min_samples_leaf=30,
        random_state=42,
    )
    model.fit(train[FEATURES], train["demand_mw"])
    joblib.dump({"model": model, "features": FEATURES}, MODELS / "demand_forecast.joblib")

    scored = model_frame.copy()
    scored["model_forecast"] = model.predict(scored[FEATURES])

    comparison = []
    methods = {
        "Same hour yesterday": "baseline_yesterday",
        "Same hour last week": "baseline_last_week",
        "Average of yesterday and last week": "baseline_blend",
        "Gradient boosting": "model_forecast",
    }
    for split in ("validation", "test"):
        part = scored[scored["split"] == split]
        for label, column in methods.items():
            row = {"split": split, "method": label, **metrics(part["demand_mw"], part[column])}
            row["evening_peak_mae_mw"] = peak_mae(part, part[column])
            comparison.append(row)

    valid_scores = {
        label: metrics(valid["demand_mw"], scored.loc[valid.index, column])["mae_mw"]
        for label, column in methods.items()
    }
    champion = min(valid_scores, key=valid_scores.get)
    champion_column = methods[champion]

    test_scored = scored[scored["split"] == "test"].copy()
    test_pred = test_scored[champion_column]
    model_test = metrics(test_scored["demand_mw"], test_scored["model_forecast"])
    week_test = metrics(test_scored["demand_mw"], test_scored["baseline_last_week"])
    improvement = round((week_test["mae_mw"] - model_test["mae_mw"]) / week_test["mae_mw"] * 100, 1)

    importance = permutation_importance(
        model,
        valid[FEATURES],
        valid["demand_mw"],
        n_repeats=4,
        random_state=42,
        scoring="neg_mean_absolute_error",
    )
    importance_rows = sorted(
        [
            {"feature": feature, "mae_increase_mw": round(float(value), 2)}
            for feature, value in zip(FEATURES, importance.importances_mean)
        ],
        key=lambda row: row["mae_increase_mw"],
        reverse=True,
    )

    daily = (
        test_scored.groupby("local_date")
        .apply(
            lambda group: pd.Series(
                {
                    "mae_mw": mean_absolute_error(group["demand_mw"], group[champion_column]),
                    "peak_demand_mw": group["demand_mw"].max(),
                    "mean_temp_c": group["temp_c"].mean(),
                    "is_holiday": int(group["is_holiday"].max()),
                    "is_weekend": int(group["is_weekend"].max()),
                }
            ),
            include_groups=False,
        )
        .reset_index()
    )
    daily["local_date"] = daily["local_date"].astype(str)
    worst = daily.sort_values("mae_mw", ascending=False).head(8)
    median_day = daily.iloc[(daily["mae_mw"] - daily["mae_mw"].median()).abs().argsort()[:1]]

    day_payload = {}
    for local_day, group in test_scored.groupby("local_date"):
        ordered = group.sort_values("ts_local")
        day_payload[str(local_day)] = [
            {
                "local_time": ts.strftime("%H:%M"),
                "actual_mw": round(float(actual), 1),
                "forecast_mw": round(float(forecast), 1),
                "last_week_mw": round(float(week), 1),
            }
            for ts, actual, forecast, week in zip(
                ordered["ts_local"],
                ordered["demand_mw"],
                ordered[champion_column],
                ordered["baseline_last_week"],
            )
        ]

    cold = test_scored[test_scored["temp_lag_24"] <= 4]
    mild = test_scored[test_scored["temp_lag_24"] > 4]
    afternoon = test_scored[test_scored["local_hour"].isin([15, 16, 17])]
    under = test_scored[champion_column] < test_scored["demand_mw"]
    peak = test_scored[test_scored["local_hour"].isin([17, 18, 19])]
    peak_under = peak[champion_column] < peak["demand_mw"]
    review = {
        "cold_hours": int(len(cold)),
        "cold_mae_mw": round(float(mean_absolute_error(cold["demand_mw"], cold[champion_column])), 2) if len(cold) else None,
        "mild_mae_mw": round(float(mean_absolute_error(mild["demand_mw"], mild[champion_column])), 2) if len(mild) else None,
        "afternoon_mae_mw": round(float(mean_absolute_error(afternoon["demand_mw"], afternoon[champion_column])), 2),
        "under_forecast_share_pct": round(float(under.mean() * 100), 1),
        "peak_bias_mw": round(float((peak[champion_column] - peak["demand_mw"]).mean()), 2),
        "peak_under_forecast_share_pct": round(float(peak_under.mean() * 100), 1),
        "rule": (
            "Use gradient boosting for the day-ahead shape. Do not treat the raw forecast as a capacity ceiling: "
            "on the autumn test period it sat below actual demand in most hours, and 13:00 to 17:00 had the largest misses. "
            "Review Tuesday and Friday forecasts before a peak-capacity decision."
        ),
    }

    evaluation = {
        "question": "How accurately can tomorrow's hourly electricity demand in Ireland be forecast, and when should a planning team review that forecast?",
        "target": "Republic of Ireland system demand, hourly average MW",
        "horizon": "Day-ahead. Each hour of the next Irish local day is forecast using only earlier demand and Dublin Airport weather.",
        "champion": champion,
        "champion_column": champion_column,
        "splits": {
            "train": {"start": str(train["local_date"].min()), "end": str(train["local_date"].max()), "hours": int(len(train))},
            "validation": {"start": str(valid["local_date"].min()), "end": str(valid["local_date"].max()), "hours": int(len(valid))},
            "test": {"start": str(test["local_date"].min()), "end": str(test["local_date"].max()), "hours": int(len(test))},
        },
        "comparison": comparison,
        "test_champion": metrics(test_scored["demand_mw"], test_pred),
        "test_model": model_test,
        "test_last_week": week_test,
        "mae_improvement_vs_last_week_pct": improvement,
        "evening_peak_mae_mw": peak_mae(test_scored, test_pred),
        "error_by_local_hour": group_mae(test_scored, test_pred, "local_hour"),
        "error_by_weekday": group_mae(test_scored, test_pred, "local_dow"),
        "error_by_temperature": band_table(
            test_scored,
            test_pred,
            "temp_lag_24",
            bins=[-20, 4, 8, 12, 16, 40],
            labels=["4 C or colder", "4 to 8 C", "8 to 12 C", "12 to 16 C", "Above 16 C"],
        ),
        "feature_importance": importance_rows[:8],
        "worst_days": worst.round(2).to_dict(orient="records"),
        "example_days": {
            "typical": str(median_day["local_date"].iloc[0]),
            "worst": str(worst["local_date"].iloc[0]),
        },
        "review_rule": review,
        "coverage": {
            "hourly_rows": int(frame["demand_mw"].notna().sum()),
            "start_local": str(frame["local_date"].min()),
            "end_local": str(frame["local_date"].max()),
            "mean_demand_mw": round(float(frame["demand_mw"].mean()), 1),
        },
        "data_centres": data_centre_context(),
        "sources": [
            "EirGrid Smart Grid Dashboard, Republic of Ireland system demand. Supported by EirGrid Group Data.",
            "Met Eireann hourly observations, Dublin Airport.",
            "CSO MEC02, metered electricity consumption.",
        ],
    }

    (OUTPUTS / "evaluation.json").write_text(json.dumps(evaluation, indent=2), encoding="utf-8")
    (OUTPUTS / "day_forecasts.json").write_text(json.dumps(day_payload), encoding="utf-8")
    test_scored[
        [
            "ts_utc",
            "ts_local",
            "local_date",
            "local_hour",
            "demand_mw",
            "baseline_yesterday",
            "baseline_last_week",
            "baseline_blend",
            "model_forecast",
        ]
    ].to_csv(OUTPUTS / "test_forecasts.csv", index=False)
    print(json.dumps({k: evaluation[k] for k in ("champion", "test_champion", "test_last_week", "mae_improvement_vs_last_week_pct", "review_rule")}, indent=2))


if __name__ == "__main__":
    main()
