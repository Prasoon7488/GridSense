
import os
import json
import joblib
import numpy as np
import pandas as pd

from typing import Literal
from uuid import UUID
import psycopg
from pydantic import BaseModel, ConfigDict, Field
from fastapi import Header, Response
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

def meter_features(previous, lag24, prediction_time):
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

    return {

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

    record = meter_features(previous, lag24, prediction_time)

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


meter_feeders = data[["meter_id", "feeder_id"]].drop_duplicates()
feeder_ids = sorted(meter_feeders["feeder_id"].dropna().unique().tolist())


@app.get("/api/v1/anomalies/feeders")
def anomaly_feeders():
    return {"feeders": feeder_ids, "latest_date": str(data.reading_ts.max().date())}


@app.get("/api/v1/anomalies")
def ranked_anomalies(feeder_id: str | None = None, top_k: int = Query(10, ge=1),
                     since: date | None = Query(None, description="Local scoring date"),
                     hour: int = Query(12, ge=0, le=23)):
    scoring_date = since or data.reading_ts.max().date()
    when = pd.Timestamp(scoring_date, tz=timezone) + pd.Timedelta(hours=hour)
    roster = meter_feeders
    if feeder_id is not None:
        if feeder_id not in feeder_ids:
            raise HTTPException(status_code=404, detail="Unknown feeder")
        roster = roster[roster.feeder_id == feeder_id]
    meters = roster.meter_id.unique()
    previous = data[data.reading_ts == when - pd.Timedelta(hours=1)].set_index("meter_id")
    day_before = data[data.reading_ts == when - pd.Timedelta(hours=24)].set_index("meter_id")
    eligible = sorted(set(meters).intersection(previous.index, day_before.index))
    version = model_path.stem
    items = []
    if eligible:
        records = [meter_features(previous.loc[m], day_before.loc[m], when) for m in eligible]
        frame = pd.DataFrame(records)[features].astype("float32")
        scores = model.predict_proba(frame)[:, list(model.classes_).index(1)]
        ordered = sorted(range(len(eligible)), key=lambda i: (-scores[i], eligible[i]))
        for rank, i in enumerate(ordered[:top_k], 1):
            meter = eligible[i]
            value = records[i]["lag_1"]
            reasons = ["Previous hour reading is missing"] if pd.isna(value) else [
                f"Previous hour consumption: {value:.3f} kWh"]
            yesterday = records[i]["lag_24"]
            if pd.notna(yesterday):
                reasons.append(f"Same hour yesterday: {yesterday:.3f} kWh")
            items.append({"rank": rank, "meter_id": meter, "feeder_id": previous.loc[meter, "feeder_id"],
                          "score": float(scores[i]), "reasons": reasons, "model_version": version,
                          "scored_at": when.isoformat()})
    return {"items": items, "model_version": version, "scored_at": when.isoformat(),
            "eligible": len(eligible), "skipped": len(meters) - len(eligible)}


class InspectionFeedback(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    outcome: Literal["confirmed", "false_positive", "no_issue", "access_denied"]
    inspector: str = Field(min_length=1, max_length=120)
    notes: str = Field(default="", max_length=2000)


@app.post("/api/v1/anomalies/{meter_id}/feedback", status_code=201)
def record_feedback(meter_id: str, feedback: InspectionFeedback, response: Response,
                    idempotency_key: UUID = Header(alias="Idempotency-Key")):
    if not meter_feeders.meter_id.eq(meter_id).any():
        raise HTTPException(404, "Unknown meter")
    inspection_id = f"UI-{idempotency_key}"
    try:
        with psycopg.connect(host=os.getenv("GRIDSENSE_DB_HOST", "127.0.0.1"),
                             port=os.getenv("GRIDSENSE_DB_PORT", "5432"),
                             dbname="gridsense", user="gs_anomaly",
                             password=os.getenv("DB_ANOMALY_PASSWORD"), connect_timeout=5) as db:
            row = db.execute("""
                INSERT INTO inspection_labels (inspection_id, meter_id, inspected_on, outcome, inspector)
                VALUES (%s, %s, (now() AT TIME ZONE 'Asia/Kolkata')::date, %s, %s)
                ON CONFLICT (inspection_id) DO NOTHING RETURNING inspection_id
            """, (inspection_id, meter_id, feedback.outcome, feedback.inspector)).fetchone()
            if row:
                if feedback.notes:
                    db.execute("INSERT INTO inspection_feedback_notes VALUES (%s, %s)",
                               (inspection_id, feedback.notes))
            else:
                saved = db.execute("""
                    SELECT meter_id, outcome, inspector, coalesce(notes, '')
                    FROM inspection_labels LEFT JOIN inspection_feedback_notes USING (inspection_id)
                    WHERE inspection_id = %s
                """, (inspection_id,)).fetchone()
                if saved != (meter_id, feedback.outcome, feedback.inspector, feedback.notes):
                    raise HTTPException(409, "This submission ID already has different feedback")
                response.status_code = 200
    except psycopg.Error:
        raise HTTPException(503, "Inspection storage unavailable. Retry the same submission.") from None
    return {"inspection_id": inspection_id, "status": "recorded"}


@app.get("/api/v1/anomalies/{meter_id}")
def meter_detail(meter_id: str, since: date, hour: int = Query(12, ge=0, le=23)):
    end = pd.Timestamp(since, tz=timezone) + pd.Timedelta(hours=hour)
    sample = data[data.reading_ts.between(end - pd.Timedelta(hours=24), end, inclusive="left")]
    history = sample[sample.meter_id == meter_id]
    if history.empty:
        raise HTTPException(404, "No readings in this meter's selected window")
    latest = history.iloc[-1]
    peers = sample[(sample.feeder_id == latest.feeder_id) & (sample.category == latest.category)
                   & (sample.meter_id != meter_id)]
    band = peers.groupby("reading_ts").value.quantile([0.1, 0.9]).unstack() if not peers.empty else pd.DataFrame()
    points = []
    for row in history.itertuples():
        limits = band.loc[row.reading_ts].tolist() if row.reading_ts in band.index else [None,None]
        points.append({"time":row.reading_ts.isoformat(), "kwh":None if pd.isna(row.value) else row.value,
                       "peer_band":[None if pd.isna(v) else v for v in limits]})
    return {"meter_id":meter_id,"feeder_id":latest.feeder_id,"category":latest.category,
            "points":points,"model_version":model_path.stem}


@app.get("/api/v1/anomalies/analysis/{feeder_id}")
def anomaly_analysis(feeder_id: str, since: date, hour: int = Query(12, ge=0, le=23)):
    from services.ml.overview import overview
    if feeder_id not in feeder_ids:
        raise HTTPException(404, "Unknown feeder")
    when = pd.Timestamp(since, tz=timezone) + pd.Timedelta(hours=hour)
    labels = pd.read_csv(root / "data/gold/inspection_labels.csv")
    items = overview(data, feeder_id, when, labels)
    return {"items":items,"scored_at":when.isoformat(),"model_version":"peer-inspection-v1"}

from services.access import protect
protect(app, "anomaly")
