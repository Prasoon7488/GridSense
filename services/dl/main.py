
import os
import json
import hashlib
import joblib
import numpy as np
import pandas as pd
import tensorflow as tf

from datetime import date
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException

# =====================================
# 1. Load environment variables
# =====================================

root = Path(__file__).resolve().parents[2]

load_dotenv(root / ".env")

models = root / os.getenv(
    "DL_MODEL_DIR",
    "services/dl/models/gru"
)

# =====================================
# 2. Create FastAPI application
# =====================================

app = FastAPI(
    title="GridSense DL API",
    description="GRU Electricity Demand Forecasting",
    version="2.0.0"
)

# =====================================
# 3. Load trained GRU model
# =====================================

model = tf.keras.models.load_model(
    models / "gru.keras",
    compile=False
)

with (models / "gru.keras").open("rb") as artifact:
    model_version = "gru-" + hashlib.file_digest(artifact, "sha256").hexdigest()[:12]

# Load scalers

feature_scaler = joblib.load(
    models / "feature_scaler.joblib"
)

target_scaler = joblib.load(
    models / "target_scaler.joblib"
)

medians = joblib.load(
    models / "medians.joblib"
)

# Load model configuration

with open(models / "config.json") as f:
    config = json.load(f)

features = config["features"]
feeders = config["feeders"]
lookback = config["lookback"]
horizon = config["horizon"]

# =====================================
# 4. Load historical dataset
# =====================================

data = pd.read_csv(
    root / "data" / "gold" / "dl_test.csv"
)

data["timestamp"] = pd.to_datetime(
    data["timestamp"],
    format="mixed",
    errors="coerce",
    utc=True
).dt.tz_convert("Asia/Kolkata")

data["load_kw"] = pd.to_numeric(
    data["load_kw"],
    errors="coerce"
)

data = data.dropna(
    subset=["timestamp", "feeder_id", "load_kw"]
)

data = data[
    np.isfinite(data["load_kw"]) &
    (data["load_kw"] >= 0)
]

# =====================================
# 5. Home endpoint
# =====================================

@app.get("/")
def home():

    return {
        "service": "GridSense DL",
        "model": "GRU",
        "status": "Running",
        "lookback_hours": lookback,
        "forecast_horizon": horizon
    }

# =====================================
# 6. Available feeders
# =====================================

@app.get("/feeders")
def get_feeders():

    return {
        "feeders": feeders,
        "total": len(feeders)
    }

# =====================================
# 7. Model performance
# =====================================

@app.get("/metrics")
def get_metrics():

    with open(models / "metrics.json") as f:
        return json.load(f)

# =====================================
# 8. Available historical date range
# =====================================

@app.get("/dates")
def get_dates(feeder_id: str = "F01"):

    if feeder_id not in feeders:
        raise HTTPException(
            status_code=404,
            detail="Feeder not found"
        )

    df = data[data["feeder_id"] == feeder_id]

    if df.empty:
        raise HTTPException(
            status_code=404,
            detail="No historical data available"
        )

    return {
        "feeder_id": feeder_id,
        "historical_start": str(
            df["timestamp"].min().date()
        ),
        "historical_end": str(
            df["timestamp"].max().date()
        ),
        "latest_possible_forecast_date": str(
            (
                df["timestamp"].max()
                + pd.Timedelta(hours=1)
            ).date()
        ),
        "required_history_hours": lookback,
        "note": "Forecast requires continuous hourly history"
    }

# =====================================
# 9. Forecast using feeder ID and date
# =====================================

@app.get("/forecast")
def forecast(
    feeder_id: str = "F01",
    forecast_date: date = date(2024, 10, 1)
):

    # Validate feeder

    if feeder_id not in feeders:

        raise HTTPException(
            status_code=404,
            detail=f"Feeder {feeder_id} not found"
        )

    # Convert selected date to timestamp

    forecast_start = pd.Timestamp(
        forecast_date,
        tz="Asia/Kolkata"
    )

    # Select only historical readings
    # before the requested forecast date

    df = data[
        (data["feeder_id"] == feeder_id) &
        (data["timestamp"] < forecast_start)
    ].copy()

    df = df.sort_values("timestamp")

    df = df.drop_duplicates(
        subset=["timestamp"]
    )

    fallback_used = False
    missing_history_hours = 0
    fallback_reason = None
    fallback_method = None

    # Build the exact 48-hour model window immediately before the requested date.
    # If the source history is incomplete, forward-fill missing readings from
    # the latest prior observation rather than silently inventing a long history.
    expected_last = forecast_start - pd.Timedelta(hours=1)
    exact_start = expected_last - pd.Timedelta(hours=lookback - 1)

    df_exact = df[df["timestamp"] >= exact_start]
    df_exact = df_exact[df_exact["timestamp"] <= expected_last]

    strict_window = len(df_exact) == lookback
    if strict_window:
        gaps = df_exact["timestamp"].diff().dropna()
        strict_window = (gaps == pd.Timedelta(hours=1)).all()

    if strict_window:
        df = df_exact.sort_values("timestamp").copy()
    else:
        if df.empty:
            raise HTTPException(
                status_code=400,
                detail=f"No historical readings are available for feeder {feeder_id}"
            )

        timeline = pd.date_range(
            exact_start,
            expected_last,
            freq="h",
            tz="Asia/Kolkata"
        )
        available = df.set_index("timestamp").sort_index()
        available = available[~available.index.duplicated(keep="last")]
        rebuilt = available.reindex(timeline)

        missing_hours = rebuilt["load_kw"].isna().sum()
        missing_history_hours = int(missing_hours)

        numeric_columns = rebuilt.select_dtypes(include=["number"]).columns
        rebuilt[numeric_columns] = rebuilt[numeric_columns].ffill()
        rebuilt[numeric_columns] = rebuilt[numeric_columns].bfill()

        if rebuilt["load_kw"].isna().all():
            raise HTTPException(
                status_code=400,
                detail=f"Insufficient historical load readings are available for feeder {feeder_id}"
            )

        median_load = float(medians.get("load_kw", rebuilt["load_kw"].dropna().median()))
        rebuilt["load_kw"] = rebuilt["load_kw"].fillna(median_load)

        rebuilt = rebuilt.reset_index().rename(columns={"index": "timestamp"})
        rebuilt["timestamp"] = pd.to_datetime(rebuilt["timestamp"], utc=True).dt.tz_convert("Asia/Kolkata")
        rebuilt["feeder_id"] = feeder_id

        rebuilt["lag_1"] = rebuilt["load_kw"].shift(1)
        rebuilt["lag_24"] = rebuilt["load_kw"].shift(24)
        rebuilt["lag_168"] = rebuilt["load_kw"].shift(168)
        rebuilt["lag_1"] = rebuilt["lag_1"].fillna(rebuilt["load_kw"])
        rebuilt["lag_24"] = rebuilt["lag_24"].fillna(rebuilt["lag_1"])
        rebuilt["lag_168"] = rebuilt["lag_168"].fillna(rebuilt["lag_24"])

        df = rebuilt
        fallback_used = True
        fallback_method = "Forward-filled missing hourly rows from the latest prior observation"
        fallback_reason = (
            f"No continuous {lookback}-hour history ended immediately before "
            f"{forecast_start.date()}; missing readings were carried forward."
        )

    if len(df) < lookback:
        raise HTTPException(
            status_code=400,
            detail=f"At least {lookback} historical readings are required"
        )

    # =================================
    # 10. Feature engineering
    # =================================

    df["hour"] = df["timestamp"].dt.hour

    df["day_of_week"] = (
        df["timestamp"].dt.day_of_week
    )

    df["hour_sin"] = np.sin(
        2 * np.pi * df["hour"] / 24
    )

    df["hour_cos"] = np.cos(
        2 * np.pi * df["hour"] / 24
    )

    # Feeder encoding

    for feeder in feeders:

        df[f"feeder_{feeder}"] = int(
            feeder == feeder_id
        )

    # Check required model features

    missing = [
        col for col in features
        if col not in df.columns
    ]

    if missing:

        raise HTTPException(
            status_code=500,
            detail=f"Missing features: {missing}"
        )

    # Convert features to numerical values

    for col in features:

        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    df = df.replace(
        [np.inf, -np.inf],
        np.nan
    )

    # Handle missing values

    df[features] = df[features].fillna(
        medians
    )

    # =================================
    # 11. Scale input data
    # =================================

    X = feature_scaler.transform(
        df[features]
    ).astype("float32")

    X = X.reshape(
        1,
        lookback,
        len(features)
    )

    # =================================
    # 12. Generate GRU predictions
    # =================================

    prediction = model.predict(
        X,
        verbose=0
    )

    prediction = target_scaler.inverse_transform(
        prediction.reshape(-1, 1)
    ).flatten()

    # Prevent negative forecasts

    prediction = np.maximum(
        prediction,
        0
    )

    # =================================
    # 13. Prepare forecast response
    # =================================

    results = []

    for i, value in enumerate(prediction):

        forecast_time = (
            forecast_start
            + pd.Timedelta(hours=i)
        )

        results.append({

            "hour_ahead": i + 1,

            "timestamp": forecast_time.isoformat(),

            "predicted_load_kw": round(
                float(value),
                2
            )
        })

    peak_index = int(np.argmax(prediction))

    # Feeder capacity

    rated_kw = None

    if "rated_kw" in df.columns:

        capacity = pd.to_numeric(
            df["rated_kw"],
            errors="coerce"
        ).dropna()

        if not capacity.empty:
            candidate = float(capacity.iloc[-1])

            if np.isfinite(candidate) and candidate > 0:
                rated_kw = candidate

    peak_load = float(np.max(prediction))

    # Calculate capacity utilization

    utilization = None
    load_status = "Unknown"

    if rated_kw is not None:

        utilization = round(
            peak_load / rated_kw * 100,
            2
        )

        if utilization > 100:
            load_status = "Overload Risk"

        elif utilization >= 80:
            load_status = "High Load"

        else:
            load_status = "Normal Load"

    history_start = forecast_start - pd.Timedelta(hours=168)
    history_timeline = pd.date_range(
        history_start,
        forecast_start - pd.Timedelta(hours=1),
        freq="h",
        tz="Asia/Kolkata"
    )
    feeder_history = data[
        (data["feeder_id"] == feeder_id) &
        (data["timestamp"] >= history_start) &
        (data["timestamp"] < forecast_start)
    ].drop_duplicates(subset=["timestamp"]).set_index("timestamp")
    history_frame = feeder_history[["load_kw"]].reindex(history_timeline)
    history_frame["load_kw"] = history_frame["load_kw"].ffill().bfill()
    previous_history = [
        {
            "timestamp": timestamp.isoformat(),
            "load_kw": round(float(load), 2)
        }
        for timestamp, load in history_frame["load_kw"].dropna().items()
    ]

    # Final JSON response

    return {

        "feeder_id": feeder_id,

        "model": "GRU",

        "data_source": "Historical CSV",

        "forecast_date": str(forecast_date),

        "forecast_start": forecast_start.isoformat(),

        "forecast_origin":
            df["timestamp"].iloc[-1].isoformat(),

        "fallback_used": fallback_used,

        "fallback_reason": fallback_reason,

        "fallback_method": fallback_method,

        "missing_history_hours": missing_history_hours,

        "forecast_horizon": horizon,

        "peak_load_kw": round(peak_load, 2),

        "minimum_load_kw": round(
            float(np.min(prediction)), 2
        ),

        "average_load_kw": round(
            float(np.mean(prediction)), 2
        ),

        "peak_time":
            results[peak_index]["timestamp"],

        "rated_capacity_kw": rated_kw,

        "capacity_utilization_percent": utilization,

        "load_status": load_status,

        "previous_history": previous_history,

        "predictions": results
    }


@app.get("/health")
def health():
    return {"status": "alive"}


@app.get("/ready")
def ready():
    if data.empty:
        raise HTTPException(503, "No historical load readings available")
    return {"status": "ready"}


@app.get("/model-info")
def model_info():
    return {"model": "GRU", "model_version": model_version, "lookback_hours": lookback,
            "horizon_hours": horizon}


@app.get("/api/v1/forecast/feeders")
def explorer_feeders():
    dates = {}
    for feeder, readings in data.groupby("feeder_id"):
        times = readings.timestamp.drop_duplicates().sort_values().reset_index(drop=True)
        blocks = times.diff().ne(pd.Timedelta(hours=1)).cumsum()
        origins = times + pd.Timedelta(hours=1)
        eligible = origins[(times.groupby(blocks).cumcount() + 1 >= lookback)
                           & origins.eq(origins.dt.normalize())]
        dates[feeder] = eligible.dt.strftime("%Y-%m-%d").tolist()
        fallback_cutoff = pd.Timestamp("2024-10-01", tz="Asia/Kolkata")
        prior_readings = readings[readings["timestamp"] < fallback_cutoff]
        if len(prior_readings) >= lookback:
            if "2024-10-01" not in dates[feeder]:
                dates[feeder].append("2024-10-01")
                dates[feeder].sort()
    return {**get_feeders(), "dates": dates}


@app.get("/api/v1/forecast/{feeder_id}")
def explorer_forecast(feeder_id: str, forecast_date: date = date(2024, 10, 1)):
    result = forecast(feeder_id, forecast_date)
    result["model_version"] = model_version
    result["points"] = [{"target_ts": p["timestamp"], "predicted_kw": p["predicted_load_kw"]} for p in result["predictions"]]
    observed = data[data.feeder_id == feeder_id].drop_duplicates("timestamp").set_index("timestamp").load_kw
    errors = {"GRU": [], "Yesterday": [], "Last week": []}
    for point in result["predictions"]:
        ts = pd.Timestamp(point["timestamp"])
        actual = observed.get(ts)
        point["actual_kw"] = float(actual) if pd.notna(actual) else None
        estimates = [point["predicted_load_kw"], observed.get(ts - pd.Timedelta(days=1)),
                     observed.get(ts - pd.Timedelta(days=7))]
        if pd.notna(actual) and all(pd.notna(x) for x in estimates):
            for name, estimate in zip(errors, estimates):
                errors[name].append(abs(float(actual) - float(estimate)))
    result["compared_hours"] = len(errors["GRU"])
    result["mae_kw"] = {name: round(float(np.mean(values)), 2) if values else None
                        for name, values in errors.items()}
    return result


from services.access import protect
protect(app, "forecast")
