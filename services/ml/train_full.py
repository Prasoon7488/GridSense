import pandas as pd
import numpy as np
import joblib

from pathlib import Path
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    average_precision_score
)

root = Path(__file__).resolve().parents[2]
gold = root / "data" / "gold"

columns = [
    "meter_id",
    "reading_ts",
    "value",
    "sanctioned_kw",
    "temp",
    "humidity_pct",
    "feeder_load_kw",
    "anomaly"
]

train = pd.read_csv(
    gold / "ml_train_labelled.csv",
    usecols=columns
)

test = pd.read_csv(
    gold / "ml_test_labelled.csv",
    usecols=columns
)

def prepare_features(df):

    df["reading_ts"] = pd.to_datetime(
        df["reading_ts"],
        format="mixed",
        errors="coerce",
        utc=True
    ).dt.tz_convert("Asia/Kolkata")

    df = df.dropna(subset=["reading_ts"])

    df = df.sort_values(
        ["meter_id", "reading_ts"]
    ).copy()

    group = df.groupby("meter_id")

    # Previous hour's consumption
    df["lag_1"] = group["value"].shift(1)

    # Verify that the previous reading is one hour earlier
    previous_time = group["reading_ts"].shift(1)

    valid_previous = (
        df["reading_ts"] - previous_time
    ) == pd.Timedelta(hours=1)

    # Consumption 24 hours earlier
    df["lag_24"] = group["value"].shift(24)

    valid_24 = (
        df["reading_ts"] -
        group["reading_ts"].shift(24)
    ) == pd.Timedelta(hours=24)

    df.loc[~valid_24, "lag_24"] = np.nan

    # Historical environmental features
    df["previous_temp"] = group["temp"].shift(1)

    df["previous_humidity"] = (
        group["humidity_pct"].shift(1)
    )

    df["previous_feeder_load"] = (
        group["feeder_load_kw"].shift(1)
    )

    capacity = df["sanctioned_kw"].where(
        df["sanctioned_kw"] > 0
    )

    df["previous_ratio"] = df["lag_1"] / capacity

    df["previous_missing"] = (
        df["lag_1"].isna().astype(int)
    )

    df["hour"] = df["reading_ts"].dt.hour
    df["day_of_week"] = df["reading_ts"].dt.dayofweek

    # Exclude rows without a valid previous hour
    return df.loc[valid_previous].copy()


train = prepare_features(train)
test = prepare_features(test)

features = [
    "lag_1",
    "lag_24",
    "previous_temp",
    "previous_humidity",
    "previous_feeder_load",
    "previous_ratio",
    "previous_missing",
    "sanctioned_kw",
    "hour",
    "day_of_week"
]

X_train = train[features].astype("float32")
y_train = train["anomaly"]

X_test = test[features].astype("float32")
y_test = test["anomaly"]

X_train = X_train.replace([np.inf, -np.inf], np.nan)
X_test = X_test.replace([np.inf, -np.inf], np.nan)

del train, test

print("Training shape:", X_train.shape)
print("Testing shape:", X_test.shape)

print("\nTraining class distribution:")
print(y_train.value_counts())

model = Pipeline([
    ("imputer", SimpleImputer(strategy="median")),

    ("classifier", RandomForestClassifier(
        n_estimators=40,
        max_depth=10,
        min_samples_leaf=10,
        class_weight="balanced",
        n_jobs=2,
        random_state=42,
        verbose=1
    ))
])

model.fit(X_train, y_train)

y_pred = model.predict(X_test)
y_prob = model.predict_proba(X_test)[:, 1]

print("Accuracy:", accuracy_score(y_test, y_pred))

print("\nClassification Report:")
print(classification_report(
    y_test, y_pred, zero_division=0
))

print("\nConfusion Matrix:")
print(confusion_matrix(y_test, y_pred))

print("\nAverage Precision:")
print(average_precision_score(y_test, y_prob))

models = Path(__file__).parent / "models"
models.mkdir(exist_ok=True)

joblib.dump(
    model,
    models / "random_forest_v2.joblib"
)

print("Version 2 model saved successfully!")