
import os
import json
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

    # Select previous 48 hours

    df = df.tail(lookback).copy()

    if len(df) < lookback:

        raise HTTPException(
            status_code=400,
            detail=f"At least {lookback} historical readings are required"
        )

    # Check continuous hourly readings

    gaps = df["timestamp"].diff().dropna()

    if not (
        gaps == pd.Timedelta(hours=1)
    ).all():

        raise HTTPException(
            status_code=400,
            detail="Historical readings contain time gaps"
        )

    # Ensure forecast starts on selected date

    expected_last = (
        forecast_start
        - pd.Timedelta(hours=1)
    )

    if df["timestamp"].iloc[-1] != expected_last:

        raise HTTPException(
            status_code=400,
            detail="Insufficient recent historical data for the selected date"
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

    # Final JSON response

    return {

        "feeder_id": feeder_id,

        "model": "GRU",

        "data_source": "Historical CSV",

        "forecast_date": str(forecast_date),

        "forecast_origin":
            df["timestamp"].iloc[-1].isoformat(),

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

        "predictions": results
    }
