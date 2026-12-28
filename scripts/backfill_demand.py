"""Backfill demand days that the monthly chart download skipped."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
DEMAND = RAW / "eirgrid_demand.csv"
CHART = (
    "https://www.smartgriddashboard.com/api/chart/"
    "?region=ROI&chartType=default&dateRange=day&dateFrom={day}&dateTo={day}&areas=demandactual"
)


def missing_days(frame: pd.DataFrame) -> list[date]:
    stamps = pd.to_datetime(frame["effective_time"], format="%d-%b-%Y %H:%M:%S")
    present = set(stamps.dt.date)
    start = date(2023, 12, 1)
    end = date(2026, 11, 30)
    missing = []
    current = start
    while current <= end:
        if current not in present:
            missing.append(current)
        current += timedelta(days=1)
    return missing


def fetch_day(day: date) -> list[dict]:
    label = day.strftime("%d-%b-%Y")
    url = CHART.format(day=label)
    last_error: Exception | None = None
    for attempt in range(1, 8):
        try:
            request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(request, timeout=40) as response:
                payload = json.loads(response.read().decode("utf-8"))
            rows = []
            for row in payload.get("Rows") or []:
                rows.append(
                    {
                        "effective_time": row.get("EffectiveTime"),
                        "field_name": row.get("FieldName"),
                        "region": row.get("Region"),
                        "value": row.get("Value"),
                    }
                )
            if len(rows) >= 80:
                return rows
            last_error = RuntimeError(f"{label} returned {len(rows)} rows")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
        time.sleep(min(8, attempt * 1.5))
    raise RuntimeError(f"Could not backfill {label}") from last_error


def main() -> None:
    frame = pd.read_csv(DEMAND)
    missing = missing_days(frame)
    print(f"missing days: {len(missing)}", flush=True)
    extra = []
    for day in missing:
        extra.extend(fetch_day(day))
        print(f"backfilled {day.isoformat()}", flush=True)
    if extra:
        frame = pd.concat([frame, pd.DataFrame(extra)], ignore_index=True)
    frame = frame.drop_duplicates(["effective_time", "field_name", "region"], keep="last")
    frame = frame.sort_values("effective_time")
    frame.to_csv(DEMAND, index=False)
    print(f"wrote {len(frame)} demand rows", flush=True)


if __name__ == "__main__":
    main()
