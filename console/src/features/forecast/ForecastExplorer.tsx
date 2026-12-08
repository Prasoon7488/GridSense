import { apiFetch } from "../../api/exchanges";
import { useEffect, useState, type FormEvent } from "react";

type Forecast = {
  model: string;
  model_version: string;
  peak_load_kw: number;
  peak_time: string;
  minimum_load_kw?: number;
  average_load_kw?: number;
  rated_capacity_kw?: number | null;
  capacity_utilization_percent?: number | null;
  load_status?: string;
  fallback_used?: boolean;
  fallback_reason?: string | null;
  missing_history_hours?: number;
  previous_history?: { timestamp: string; load_kw: number }[];
  predictions: { timestamp: string; predicted_load_kw: number; actual_kw: number | null }[];
};

const hour = (stamp: string) =>
  new Date(stamp).toLocaleTimeString("en-GB", {
    timeZone: "Asia/Kolkata",
    hour: "2-digit",
    minute: "2-digit"
  });

const dayLabel = (stamp: string) =>
  new Date(stamp).toLocaleDateString("en-GB", {
    timeZone: "Asia/Kolkata",
    day: "2-digit",
    month: "short"
  });

export function ForecastExplorer() {
  const [feeders, setFeeders] = useState<string[]>([]);
  const [feeder, setFeeder] = useState("F01");
  const [date, setDate] = useState("");
  const [manualDate, setManualDate] = useState(false);
  const [dates, setDates] = useState<Record<string, string[]>>({});
  const [result, setResult] = useState<Forecast | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    apiFetch("/api/v1/forecast/feeders").then(async response => {
      if (!response.ok) throw Error();
      const data = await response.json();
      if (!Array.isArray(data.feeders)) throw Error();
      const available = data.dates ?? {};
      setManualDate(!data.dates);
      setDates(available);
      setFeeders(data.feeders);
      const first = data.feeders.find((id: string) => available[id]?.length) ?? data.feeders[0] ?? "";
      setFeeder(first);
      if (data.dates) {
        const defaultDate = available[first]?.includes("2024-10-01")
          ? "2024-10-01"
          : available[first]?.at(-1) ?? "";
        setDate(defaultDate);
      } else {
        setDate("2024-10-01");
      }
    }).catch(() => setError("Forecast service unavailable."));
  }, []);

  async function load(event: FormEvent) {
    event.preventDefault();
    setResult(null);
    setBusy(true);
    setError("");
    try {
      const response = await apiFetch(
        "/api/v1/forecast/" + encodeURIComponent(feeder) + "?forecast_date=" + date
      );
      if (!response.ok) {
        const problem = await response.json().catch(() => null);
        throw Error(problem?.detail || "Forecast service unavailable.");
      }
      setResult(await response.json());
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Forecast unavailable.");
    } finally {
      setBusy(false);
    }
  }

  const history = result?.previous_history ?? [];
  const predictions = result?.predictions ?? [];
  const chartValues: number[] = [];
  history.forEach(point => chartValues.push(point.load_kw));
  predictions.forEach(point => chartValues.push(point.predicted_load_kw));
  const chartMax = Math.max(1, ...chartValues);
  const chartLeft = 62;
  const chartRight = 882;
  const chartTop = 24;
  const chartBottom = 262;
  const count = Math.max(1, chartValues.length - 1);
  const chartX = (index: number) =>
    chartLeft + index * (chartRight - chartLeft) / count;
  const chartY = (value: number) =>
    chartBottom - value / chartMax * (chartBottom - chartTop);
  const historyPoints = history
    .map((point, index) => chartX(index) + "," + chartY(point.load_kw))
    .join(" ");
  const offset = history.length;
  const forecastPoints = predictions
    .map((point, index) => chartX(offset + index) + "," + chartY(point.predicted_load_kw))
    .join(" ");
  const forecastX = chartX(offset);
  const peakIndex = predictions.findIndex(point => point.timestamp === result?.peak_time);

  return (
    <div className="forecast-page">
      <form className="forecast-controls" onSubmit={load} onChange={() => setResult(null)}>
        <fieldset disabled={busy}>
          <legend>Day-ahead load forecast</legend>
          <label>
            Feeder
            <select
              value={feeder}
              onChange={event => {
                setFeeder(event.target.value);
                if (!manualDate) setDate(dates[event.target.value]?.at(-1) ?? "");
              }}
            >
              {feeders.map(item => <option key={item}>{item}</option>)}
            </select>
          </label>
          <label>
            Forecast date
            {manualDate ? (
              <input type="date" required value={date} onChange={event => setDate(event.target.value)} />
            ) : (
              <select required value={date} onChange={event => setDate(event.target.value)}>
                {(dates[feeder] ?? []).map(item => <option key={item}>{item}</option>)}
              </select>
            )}
          </label>
        </fieldset>
        <button disabled={busy || !date}>
          {busy ? "Forecasting…" : "Generate forecast"}
        </button>
      </form>

      {feeder && feeders.length > 0 && !date && (
        <p>No forecastable dates are available for this feeder.</p>
      )}
      {error && <p className="forecast-alert" role="alert">{error}</p>}

      {result && (
        <section className="forecast-panel">
          <div className="forecast-heading">
            <div>
              <span className="forecast-kicker">{feeder} · 24-hour outlook</span>
              <h2>Load forecast</h2>
            </div>
            <span className="status-chip">{result.load_status ?? "Status unavailable"}</span>
          </div>

          <div className="forecast-meta">
            <span>Model <strong>{result.model}</strong></span>
            <span>Version <code>{result.model_version ?? "Unavailable"}</code></span>
          </div>

          {result.fallback_used && (
            <p className="fallback-banner" role="status">
              <strong>Fallback applied.</strong> {result.fallback_reason}
              {" "}Missing readings: {result.missing_history_hours ?? 0} hour(s).
            </p>
          )}

          <div className="forecast-metrics">
            <article>
              <span>Forecast peak</span>
              <strong>{result.peak_load_kw} kW</strong>
              <small>at {hour(result.peak_time)} IST</small>
            </article>
            <article>
              <span>Average load</span>
              <strong>{result.average_load_kw?.toFixed(2) ?? "—"} kW</strong>
              <small>next 24 hours</small>
            </article>
            <article>
              <span>Minimum load</span>
              <strong>{result.minimum_load_kw?.toFixed(2) ?? "—"} kW</strong>
              <small>next 24 hours</small>
            </article>
            <article>
              <span>Capacity utilization</span>
              <strong>{result.capacity_utilization_percent?.toFixed(2) ?? "—"}%</strong>
              <small>{result.rated_capacity_kw ? result.rated_capacity_kw + " kW rated" : "Capacity unavailable"}</small>
            </article>
          </div>

          <div className="forecast-chart-card">
            <div className="chart-heading">
              <div>
                <span>Demand trend</span>
                <h3>Previous 7 days &amp; next 24 hours</h3>
              </div>
              <div className="chart-legend">
                <span><i className="history-key" />History</span>
                <span><i className="forecast-key" />Forecast</span>
              </div>
            </div>

            <svg
              className="forecast-chart"
              viewBox="0 0 920 300"
              role="img"
              aria-label="Seven days of historical feeder load and the next 24-hour forecast"
            >
              <line x1={chartLeft} x2={chartRight} y1={chartBottom} y2={chartBottom} stroke="#dde7e2" />
              <line x1={chartLeft} x2={chartRight} y1={chartTop + 119.5} y2={chartTop + 119.5} stroke="#dde7e2" />
              <line x1={chartLeft} x2={chartRight} y1={chartTop} y2={chartTop} stroke="#dde7e2" />
              <text x={chartLeft - 12} y={chartBottom + 4} textAnchor="end" className="chart-axis">0</text>
              <text x={chartLeft - 12} y={chartTop + 4} textAnchor="end" className="chart-axis">{Math.round(chartMax)}</text>
              {history.map((point, index) => index % 24 === 0 ? (
                <text
                  key={point.timestamp}
                  x={chartX(index)}
                  y="286"
                  textAnchor="middle"
                  className="chart-axis"
                >
                  {dayLabel(point.timestamp)}
                </text>
              ) : null)}
              <text x={forecastX} y="286" textAnchor="start" className="chart-axis forecast-axis">Forecast start</text>
              <text x={chartRight} y="286" textAnchor="end" className="chart-axis forecast-axis">24h</text>
              <line x1={forecastX} x2={forecastX} y1={chartTop} y2={chartBottom} stroke="#81968f" strokeDasharray="5 5" />
              {historyPoints && (
                <polyline fill="none" stroke="#6e879d" strokeWidth="2.5" strokeLinejoin="round" points={historyPoints} />
              )}
              {forecastPoints && (
                <polyline fill="none" stroke="#175a48" strokeWidth="3.5" strokeLinejoin="round" points={forecastPoints} />
              )}
              {peakIndex >= 0 && (
                <g>
                  <circle
                    cx={chartX(offset + peakIndex)}
                    cy={chartY(result.peak_load_kw)}
                    r="6"
                    fill="#b95014"
                    stroke="#fff"
                    strokeWidth="3"
                  />
                  <text
                    x={chartX(offset + peakIndex)}
                    y={chartY(result.peak_load_kw) - 12}
                    textAnchor="middle"
                    className="peak-label"
                  >
                    Peak {result.peak_load_kw} kW
                  </text>
                </g>
              )}
            </svg>
            <div className="chart-footer">
              <span>Load in kW</span>
              <span>Times shown in IST</span>
            </div>
          </div>

        </section>
      )}
    </div>
  );
}
