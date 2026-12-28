"""Serve the Ireland day-ahead electricity demand evaluation page."""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).resolve().parents[1]
EVAL_PATH = ROOT / "outputs" / "evaluation.json"
DAYS_PATH = ROOT / "outputs" / "day_forecasts.json"
STATIC = Path(__file__).resolve().parent / "static"

app = FastAPI(title="Ireland Electricity Demand Forecast", version="1.0.0")
app.mount("/static", StaticFiles(directory=STATIC), name="static")

evaluation = json.loads(EVAL_PATH.read_text(encoding="utf-8"))
day_forecasts = json.loads(DAYS_PATH.read_text(encoding="utf-8"))


@app.get("/")
def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "champion": evaluation["champion"]}


@app.get("/api/evaluation")
def get_evaluation() -> dict:
    return evaluation


@app.get("/api/days/{local_date}")
def get_day(local_date: str) -> dict:
    if local_date not in day_forecasts:
        raise HTTPException(status_code=404, detail="That local date is not in the test period.")
    return {"local_date": local_date, "hours": day_forecasts[local_date]}
