
import os
import json
import joblib
import numpy as np
import pandas as pd

from datetime import date
from pathlib import Path
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query

# =====================================
# 1. Load environment variables
# =====================================

root = Path(__file__).resolve().parents[2]

load_dotenv(root / ".env")

model_path = root / os.getenv(
    "ML_MODEL_PATH",
    "services/ml/models/random_forest_v2.joblib"
)

timezone = os.getenv(
    "ML_TIMEZONE",
    "Asia/Kolkata"
)

# =====================================
# 2. Create FastAPI application
# =====================================

app = FastAPI(
    title="GridSense ML API",
    description="Random Forest Anomaly Risk Prediction",
    version="1.0.0"
)

# =====================================
# 3. Load trained Random Forest model
# =====================================

model = joblib.load(model_path)

features = list(model.feature_names_in_)

# =====================================
# 4. Load historical dataset
# =====================================

data = pd.read_csv(
    root / "data" / "gold" / "ml_test_labelled.csv"
)

data["reading_ts"] = pd.to_datetime(
    data["reading_ts"],
    format="mixed",
    errors="coerce",
    utc=True
).dt.tz_convert(timezone)

data = data.dropna(
    subset=["reading_ts", "meter_id"]
)

data["meter_id"] = data["meter_id"].astype(str)

numeric_columns = [
    "value",
    "sanctioned_kw",
    "temp",
    "humidity_pct",
    "feeder_load_kw"
]

for col in numeric_columns:

    data[col] = pd.to_numeric(
        data[col],
        errors="coerce"
    )

data = data.replace(
    [np.inf, -np.inf],
    np.nan
)

data = data.sort_values("reading_ts")

data = data.drop_duplicates(
    subset=["meter_id", "reading_ts"]
)

# =====================================
# 5. Home endpoint
# =====================================

@app.get("/")
def home():

    return {
        "service": "GridSense ML",
        "model": "Random Forest V2",
        "status": "Running",
        "total_meters": int(
            data["meter_id"].nunique()
        ),
        "total_records": len(data),
        "features": features
    }

# =====================================
# 6. Available meter IDs
# =====================================

@app.get("/meters")
def get_meters(
    limit: int = Query(100, ge=1, le=10000)
):

    meters = sorted(
        data["meter_id"].unique().tolist()
    )

    return {
        "total_meters": len(meters),
        "meters": meters[:limit]
    }

# =====================================
# 7. Available historical dates
# =====================================

@app.get("/dates")
def get_dates(meter_id: str = "M000100"):

    df = data[
        data["meter_id"] == meter_id
    ]

    if df.empty:

        raise HTTPException(
            status_code=404,
            detail="Meter not found"
        )

    return {
        "meter_id": meter_id,

        "historical_start":
            df["reading_ts"].min().isoformat(),

        "historical_end":
            df["reading_ts"].max().isoformat(),

        "total_readings": len(df),

        "required_history_hours": 24
    }

# =====================================
# 8. Model performance
# =====================================

@app.get("/metrics")
def get_metrics():

    metrics_path = (
        model_path.parent / "metrics_v2.json"
    )

    if metrics_path.exists():

        with open(metrics_path) as f:
            return json.load(f)

    # Previously reported V2 evaluation
    return {
        "model": "Random Forest V2",
        "accuracy": 0.7684728906,
        "accuracy_percent": 76.85,
        "precision_percent": 0.178,
        "recall_percent": 24.38,
        "f1_percent": 0.353,
        "source": "Previously reported test results",
        "label_type": "Rule-based pseudo-labels"
    }

# =====================================
# 9. Predict anomaly risk
# =====================================

@app.get("/predict")
def predict(

    meter_id: str = "M000100",

    prediction_date: date = date(2024, 9, 25),

    hour: int = Query(12, ge=0, le=23)

):

    # Convert selected date and hour

    prediction_time = (
        pd.Timestamp(
            prediction_date,
            tz=timezone
        )
        + pd.Timedelta(hours=hour)
    )

    # Select only historical readings

    df = data[
        (data["meter_id"] == meter_id) &
        (data["reading_ts"] < prediction_time)
    ].copy()

    if df.empty:

        raise HTTPException(
            status_code=404,
            detail="Meter or historical readings not found"
        )

    # Previous hour and previous day

    previous_hour = (
        prediction_time
        - pd.Timedelta(hours=1)
    )

    previous_day = (
        prediction_time
        - pd.Timedelta(hours=24)
    )

    lag1_rows = df[
        df["reading_ts"] == previous_hour
    ]

    lag24_rows = df[
        df["reading_ts"] == previous_day
    ]

    # Validate historical readings

    if lag1_rows.empty:

        raise HTTPException(
            status_code=400,
            detail="Previous hour reading unavailable"
        )

    if lag24_rows.empty:

        raise HTTPException(
            status_code=400,
            detail="Previous 24-hour lag reading unavailable"
        )

    previous = lag1_rows.iloc[-1]

    lag24 = lag24_rows.iloc[-1]

    lag_1_value = previous["value"]

    lag_24_value = lag24["value"]

    sanctioned_kw = previous["sanctioned_kw"]

    # Consumption ratio

    previous_ratio = np.nan

    if (
        pd.notna(sanctioned_kw)
        and sanctioned_kw > 0
        and pd.notna(lag_1_value)
    ):

        previous_ratio = (
            lag_1_value / sanctioned_kw
        )

    # Missing reading indicator

    previous_missing = int(
        pd.isna(lag_1_value)
    )

    # =================================
    # 10. Prepare model features
    # =================================

    record = {

        "lag_1": lag_1_value,

        "lag_24": lag_24_value,

        "previous_temp":
            previous["temp"],

        "previous_humidity":
            previous["humidity_pct"],

        "previous_feeder_load":
            previous["feeder_load_kw"],

        "previous_ratio":
            previous_ratio,

        "previous_missing":
            previous_missing,

        "sanctioned_kw":
            sanctioned_kw,

        "hour":
            prediction_time.hour,

        "day_of_week":
            prediction_time.dayofweek
    }

    X = pd.DataFrame([record])

    # Match exact model feature order

    missing_features = [
        col for col in features
        if col not in X.columns
    ]

    if missing_features:

        raise HTTPException(
            status_code=500,
            detail=f"Missing model features: {missing_features}"
        )

    X = X[features].astype("float32")

    # =================================
    # 11. Random Forest prediction
    # =================================

    prediction = int(
        model.predict(X)[0]
    )

    class_index = list(
        model.classes_
    ).index(1)

    probability = float(
        model.predict_proba(X)[0][class_index]
    )

    if prediction == 1:

        result = "Anomaly Risk Detected"

        recommendation = (
            "Review recent meter readings before inspection."
        )

    else:

        result = "No Anomaly Predicted"

        recommendation = (
            "Continue routine monitoring."
        )

    # =================================
    # 12. Final JSON response
    # =================================

    return {

        "meter_id": meter_id,

        "model": "Random Forest V2",

        "prediction_date": str(prediction_date),

        "prediction_time":
            prediction_time.isoformat(),

        "data_source": "Historical CSV",

        "anomaly": prediction,

        "anomaly_score": round(
            probability, 4
        ),

        "anomaly_score_percent": round(
            probability * 100, 2
        ),

        "status": result,

        "recommendation": recommendation,

        "label_type": "Rule-based pseudo-labels",

        "note": "Model risk score is not confirmed meter fraud"
    }
