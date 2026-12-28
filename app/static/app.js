const featureLabels = {
  local_dow: "Weekday",
  demand_lag_24: "Demand yesterday",
  demand_same_hour_7d: "Same hour, previous 7 days",
  demand_lag_168: "Demand last week",
  local_hour: "Hour of day",
  is_holiday: "Public holiday",
  prev_day_mean: "Previous day mean",
  prev_day_peak: "Previous day peak",
};

function mw(value) {
  return `${Number(value).toFixed(1)} MW`;
}

function bars(target, rows, labelKey, valueKey, suffix) {
  const max = Math.max(...rows.map((row) => Number(row[valueKey])), 1);
  target.innerHTML = rows.map((row) => {
    const width = (Number(row[valueKey]) / max) * 100;
    return `<div class="bar-row"><span>${row[labelKey]}</span><div class="track"><div class="fill" style="width:${width}%"></div></div><span>${Number(row[valueKey]).toFixed(1)}${suffix}</span></div>`;
  }).join("");
}

function drawDay(hours) {
  const svg = document.getElementById("day-chart");
  const width = 720;
  const height = 280;
  const pad = { left: 48, right: 16, top: 18, bottom: 36 };
  const values = hours.flatMap((row) => [row.actual_mw, row.forecast_mw, row.last_week_mw]);
  const min = Math.min(...values) - 80;
  const max = Math.max(...values) + 80;
  const x = (index) => pad.left + (index / Math.max(hours.length - 1, 1)) * (width - pad.left - pad.right);
  const y = (value) => pad.top + (1 - (value - min) / (max - min)) * (height - pad.top - pad.bottom);
  const path = (key) => hours.map((row, index) => `${index === 0 ? "M" : "L"}${x(index).toFixed(1)},${y(row[key]).toFixed(1)}`).join(" ");
  const ticks = hours.filter((_, index) => index % 3 === 0).map((row, index) => {
    const hourIndex = index * 3;
    return `<text x="${x(hourIndex)}" y="${height - 12}" text-anchor="middle" font-size="11" fill="#5d6d78">${row.local_time}</text>`;
  }).join("");
  svg.innerHTML = `
    <path d="${path("last_week_mw")}" fill="none" stroke="#9aa8b1" stroke-width="2"></path>
    <path d="${path("forecast_mw")}" fill="none" stroke="#0f6e6b" stroke-width="2.5"></path>
    <path d="${path("actual_mw")}" fill="none" stroke="#0e3b3a" stroke-width="2.5"></path>
    ${ticks}
    <text x="52" y="16" font-size="12" fill="#0e3b3a">Actual</text>
    <text x="108" y="16" font-size="12" fill="#0f6e6b">Forecast</text>
    <text x="178" y="16" font-size="12" fill="#9aa8b1">Same hour last week</text>
  `;
}

async function loadDay(localDate) {
  const response = await fetch(`/api/days/${localDate}`);
  const payload = await response.json();
  drawDay(payload.hours);
  const misses = payload.hours.map((row) => Math.abs(row.forecast_mw - row.actual_mw));
  const mae = misses.reduce((sum, value) => sum + value, 0) / misses.length;
  document.getElementById("day-note").textContent = `${localDate}: average absolute error ${mae.toFixed(1)} MW across ${payload.hours.length} local hours.`;
  document.getElementById("day-select").value = localDate;
}

async function main() {
  const evaluation = await fetch("/api/evaluation").then((response) => response.json());
  const test = evaluation.test_champion;
  document.getElementById("champion-name").textContent = evaluation.champion;
  document.getElementById("decision-note").textContent =
    `On the later test period the average miss is ${test.mae_mw} MW. ${evaluation.review_rule.rule}`;

  document.getElementById("kpis").innerHTML = [
    ["Test MAE", mw(test.mae_mw)],
    ["Test MAPE", `${test.mape_pct}%`],
    ["Evening peak MAE", mw(evaluation.evening_peak_mae_mw)],
    ["Better than last week", `${evaluation.mae_improvement_vs_last_week_pct}%`],
  ].map(([label, value]) => `<div class="kpi"><span>${label}</span><strong>${value}</strong></div>`).join("");

  document.getElementById("method-table").innerHTML = evaluation.comparison.map((row) => {
    const champion = row.split === "test" && row.method === evaluation.champion ? "champion" : "";
    return `<tr class="${champion}"><td>${row.method}</td><td>${row.split}</td><td>${row.mae_mw}</td><td>${row.rmse_mw}</td><td>${row.mape_pct}%</td><td>${row.evening_peak_mae_mw}</td><td>${row.bias_mw}</td></tr>`;
  }).join("");

  const dates = [];
  const start = new Date(`${evaluation.splits.test.start}T00:00:00`);
  const end = new Date(`${evaluation.splits.test.end}T00:00:00`);
  for (let day = new Date(start); day <= end; day.setDate(day.getDate() + 1)) {
    const year = day.getFullYear();
    const month = String(day.getMonth() + 1).padStart(2, "0");
    const date = String(day.getDate()).padStart(2, "0");
    dates.push(`${year}-${month}-${date}`);
  }
  const select = document.getElementById("day-select");
  select.innerHTML = dates.map((value) => `<option value="${value}">${value}</option>`).join("");
  select.addEventListener("change", () => loadDay(select.value));

  document.getElementById("day-buttons").innerHTML = `
    <button type="button" data-day="${evaluation.example_days.typical}">Typical test day</button>
    <button type="button" data-day="${evaluation.example_days.worst}">Hardest test day</button>
  `;
  document.getElementById("day-buttons").addEventListener("click", (event) => {
    const day = event.target.getAttribute("data-day");
    if (day) loadDay(day);
  });

  bars(
    document.getElementById("hour-bars"),
    evaluation.error_by_local_hour.map((row) => ({ label: `${String(row.local_hour).padStart(2, "0")}:00`, mae_mw: row.mae_mw })),
    "label",
    "mae_mw",
    "",
  );
  bars(document.getElementById("temp-bars"), evaluation.error_by_temperature, "band", "mae_mw", "");
  document.getElementById("temp-note").textContent =
    `Cold hours were not the main problem. Hours after a previous day at 4 C or colder missed by ${evaluation.review_rule.cold_mae_mw} MW. The largest misses were in the afternoon.`;

  bars(
    document.getElementById("importance"),
    evaluation.feature_importance.map((row) => ({ label: featureLabels[row.feature] || row.feature, mae_increase_mw: row.mae_increase_mw })),
    "label",
    "mae_increase_mw",
    "",
  );

  document.getElementById("worst-table").innerHTML = evaluation.worst_days.map((row) =>
    `<tr><td>${row.local_date}</td><td>${Number(row.mae_mw).toFixed(1)}</td><td>${Number(row.peak_demand_mw).toFixed(0)}</td><td>${Number(row.mean_temp_c).toFixed(1)} C</td></tr>`
  ).join("");

  const centres = evaluation.data_centres;
  document.getElementById("context-note").textContent =
    `In ${centres.year}, CSO metered data-centre electricity was ${centres.data_centre_gwh.toLocaleString("en-IE")} GWh, ${centres.data_centre_share_pct}% of metered consumption. That is why Irish demand forecasting matters to large employers. This model forecasts national system demand, not one campus.`;

  document.getElementById("limits").innerHTML = [
    "The target is Republic of Ireland system demand published by EirGrid, not the load of a single data centre or factory.",
    "The day-ahead forecast uses yesterday’s Dublin Airport weather, including wind speed. A live system would use a weather forecast for tomorrow.",
    "EirGrid wind and solar generation were left out of this run because those dashboard feeds were unavailable during download. Demand itself comes from the same EirGrid dashboard.",
    "Clock-change days are kept. Features use UTC lags, and the charts use Irish local time.",
    "December 2026 is left out because the Dublin Airport hourly file currently ends on 1 December 2026.",
    "A lower error than last week is useful for planning. It does not remove the need for a margin on the afternoon and evening peak.",
  ].map((item) => `<li>${item}</li>`).join("");

  await loadDay(evaluation.example_days.typical);
}

main().catch((error) => {
  document.getElementById("decision-note").textContent = `The evaluation could not be loaded: ${error}`;
});
