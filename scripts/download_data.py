"""Download EirGrid demand, wind, and solar, plus weather and CSO electricity context."""

from __future__ import annotations

import csv
import json
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
START = date(2023, 12, 1)
END = date(2026, 11, 30)
AREAS = {
    "demand": "demandactual",
    "wind": "windactual",
    "solar": "solaractual",
}
CHART = (
    "https://www.smartgriddashboard.com/api/chart/"
    "?region=ROI&chartType=default&dateRange=day&dateFrom={day}&dateTo={day}&areas={area}"
)
DASHBOARD = (
    "https://www.smartgriddashboard.com/DashboardService.svc/data"
    "?area={area}&region=ROI&datefrom={day}&dateto={next_day}"
)
WEATHER_URL = "https://clidata.met.ie/cli/climate_data/webdata/hly532.csv"
MEC02_URL = "https://ws.cso.ie/public/api.restful/PxStat.Data.Cube_API.ReadDataset/MEC02/CSV/1.0/en"
USER_AGENT = "Mozilla/5.0 (Ireland electricity demand portfolio)"


def fetch(url: str, timeout: int = 40) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read()


def daterange(start: date, end: date) -> list[date]:
    days = []
    current = start
    while current <= end:
        days.append(current)
        current += timedelta(days=1)
    return days


def day_cache(name: str, day: date) -> Path:
    folder = RAW / "cache" / name
    folder.mkdir(parents=True, exist_ok=True)
    return folder / f"{day.isoformat()}.json"


def parse_rows(payload: dict, day: date) -> list[dict]:
    label = day.strftime("%d-%b-%Y")
    rows = []
    for row in payload.get("Rows") or []:
        effective = row.get("EffectiveTime") or ""
        if not effective.startswith(label):
            continue
        rows.append(
            {
                "effective_time": effective,
                "field_name": row.get("FieldName"),
                "region": row.get("Region"),
                "value": row.get("Value"),
            }
        )
    return rows


def chart_day(area: str, day: date) -> list[dict]:
    label = day.strftime("%d-%b-%Y")
    next_day = (day + timedelta(days=1)).strftime("%d-%b-%Y")
    urls = [
        CHART.format(day=label, area=area),
        DASHBOARD.format(area=area, day=label, next_day=next_day),
    ]
    last_error: Exception | None = None
    for attempt in range(1, 8):
        url = urls[(attempt - 1) % len(urls)]
        try:
            payload = json.loads(fetch(url).decode("utf-8"))
            rows = parse_rows(payload, day)
            if len(rows) >= 80:
                return rows
            last_error = RuntimeError(f"{area} {label} returned {len(rows)} rows")
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, UnicodeDecodeError) as exc:
            last_error = exc
        time.sleep(min(6, 0.6 * attempt))
    raise RuntimeError(f"Failed {area} {label}") from last_error


def series_complete(path: Path) -> bool:
    if not path.exists() or path.stat().st_size < 100_000:
        return False
    with path.open(encoding="utf-8") as handle:
        rows = sum(1 for _ in handle) - 1
    return rows >= 100_000


def download_series(name: str, area: str) -> None:
    dest = RAW / f"eirgrid_{name}.csv"
    if series_complete(dest):
        print(f"skip {dest.name}", flush=True)
        return

    days = daterange(START, END)
    pending = [day for day in days if not day_cache(name, day).exists()]
    print(f"{name}: {len(days) - len(pending)} days cached, {len(pending)} remaining", flush=True)

    failed: list[date] = []
    completed = 0
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = {pool.submit(chart_day, area, day): day for day in pending}
        for future in as_completed(futures):
            day = futures[future]
            try:
                rows = future.result()
            except RuntimeError:
                failed.append(day)
                continue
            day_cache(name, day).write_text(json.dumps(rows), encoding="utf-8")
            completed += 1
            if completed % 50 == 0 or completed == len(pending):
                print(f"{name}: saved {completed}/{len(pending)} new days", flush=True)

    for day in failed:
        rows = chart_day(area, day)
        day_cache(name, day).write_text(json.dumps(rows), encoding="utf-8")
        print(f"{name}: recovered {day.isoformat()}", flush=True)

    with dest.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["effective_time", "field_name", "region", "value"])
        writer.writeheader()
        for day in days:
            cached = day_cache(name, day)
            if not cached.exists():
                raise RuntimeError(f"Missing {name} {day.isoformat()}")
            writer.writerows(json.loads(cached.read_text(encoding="utf-8")))
    print(f"{name}: wrote {dest.name}", flush=True)


def download_file(url: str, dest: Path) -> None:
    if dest.exists() and dest.stat().st_size > 1000:
        print(f"skip {dest.name}", flush=True)
        return
    print(f"download {dest.name}", flush=True)
    dest.write_bytes(fetch(url, timeout=180))
    print(f"saved {dest.name} ({dest.stat().st_size} bytes)", flush=True)


def main() -> None:
    RAW.mkdir(parents=True, exist_ok=True)
    download_file(WEATHER_URL, RAW / "dublin_airport_hourly.csv")
    download_file(MEC02_URL, RAW / "mec02_electricity.csv")
    for name, area in AREAS.items():
        download_series(name, area)
    print("download complete", flush=True)


if __name__ == "__main__":
    main()
