
import pandas as pd
import numpy as np
import tensorflow as tf
import matplotlib.pyplot as plt
import joblib
import json

from pathlib import Path

from sklearn.preprocessing import MinMaxScaler
from sklearn.metrics import (
    mean_absolute_error,
    mean_squared_error,
    r2_score
)

from tensorflow.keras.models import Sequential
from tensorflow.keras.layers import (
    Input, GRU, Dense, Dropout
)
from tensorflow.keras.callbacks import EarlyStopping

tf.keras.utils.set_random_seed(42)

# =====================================
# STEP 1: Define paths and settings
# =====================================

root = Path(__file__).resolve().parents[2]
gold = root / "data" / "gold"

models = Path(__file__).parent / "models" / "gru"

models.mkdir(parents=True, exist_ok=True)

LOOKBACK = 48
HORIZON = 24
TARGET = "load_kw"

# =====================================
# STEP 2: Load datasets
# =====================================

train = pd.read_csv(gold / "dl_train.csv")
test = pd.read_csv(gold / "dl_test.csv")

print("Training dataset:", train.shape)
print("Testing dataset:", test.shape)

print("\nColumns:")
print(train.columns.tolist())

# =====================================
# STEP 3: Data preprocessing
# =====================================

def preprocess(df):

    df = df.copy()

    df["timestamp"] = pd.to_datetime(
        df["timestamp"],
        format="mixed",
        errors="coerce",
        utc=True
    ).dt.tz_convert("Asia/Kolkata")

    df[TARGET] = pd.to_numeric(
        df[TARGET], errors="coerce"
    )

    df = df.replace([np.inf, -np.inf], np.nan)

    df = df.dropna(
        subset=["timestamp", "feeder_id", TARGET]
    )

    df = df[df[TARGET] >= 0]

    df = df.drop_duplicates(
        subset=["feeder_id", "timestamp"]
    )

    df = df.sort_values(
        ["feeder_id", "timestamp"]
    )

    # Calendar features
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

    return df.reset_index(drop=True)


train = preprocess(train)
test = preprocess(test)

if train.empty or test.empty:
    raise ValueError("Empty training or testing data")

if train["timestamp"].max() >= test["timestamp"].min():
    raise ValueError("Train-test timestamps overlap")

# =====================================
# STEP 4: Create validation dataset
# =====================================

timestamps = train["timestamp"].sort_values().unique()

cutoff = timestamps[int(len(timestamps) * 0.85)]

validation = train[
    train["timestamp"] >= cutoff
].copy()

train = train[
    train["timestamp"] < cutoff
].copy()

print("\nTraining rows:", len(train))
print("Validation rows:", len(validation))
print("Testing rows:", len(test))

# =====================================
# STEP 5: Feature selection
# =====================================

features = [
    "load_kw",
    "hour_sin",
    "hour_cos",
    "day_of_week"
]

optional_features = [
    "temp",
    "humidity_pct",
    "is_holiday",
    "rated_kw",
    "lag_1",
    "lag_24",
    "lag_168",
    "is_weekend",
    "is_outage",
    "month",
    "n_meters"
]
for col in optional_features:

    if all(
        col in df.columns
        for df in [train, validation, test]
    ):

        for df in [train, validation, test]:

            df[col] = pd.to_numeric(
                df[col], errors="coerce"
            ).replace([np.inf, -np.inf], np.nan)

        if train[col].notna().any():
            features.append(col)

# Feeder encoding
feeders = sorted(train["feeder_id"].unique())

for feeder in feeders:

    name = f"feeder_{feeder}"

    for df in [train, validation, test]:

        df[name] = (
            df["feeder_id"] == feeder
        ).astype(int)

    features.append(name)

print("\nSelected features:")
print(features)

# =====================================
# STEP 6: Missing value handling
# =====================================

# Calculate medians from training only
medians = train[features].median()

for df in [train, validation, test]:

    df[features] = df[features].fillna(
        medians
    )

# =====================================
# STEP 7: MinMaxScaler
# =====================================

feature_scaler = MinMaxScaler()
target_scaler = MinMaxScaler()

feature_scaler.fit(train[features])

target_scaler.fit(
    train[[TARGET]].to_numpy()
)

# =====================================
# STEP 8: Create time-series sequences
# =====================================

def create_sequences(df):

    X = []
    y = []

    for feeder_id, group in df.groupby("feeder_id"):

        if feeder_id not in feeders:
            print("Skipping unseen feeder:", feeder_id)
            continue

        group = group.sort_values("timestamp")

        # Identify continuous hourly blocks
        gaps = group["timestamp"].diff()

        blocks = (
            gaps != pd.Timedelta(hours=1)
        ).cumsum()

        for _, block in group.groupby(blocks):

            if len(block) < LOOKBACK + HORIZON:
                continue

            input_values = feature_scaler.transform(
                block[features]
            ).astype("float32")

            target_values = target_scaler.transform(
                block[[TARGET]].to_numpy()
            ).flatten().astype("float32")

            for i in range(
                len(block) - LOOKBACK - HORIZON + 1
            ):

                X.append(
                    input_values[i:i + LOOKBACK]
                )

                y.append(
                    target_values[
                        i + LOOKBACK:
                        i + LOOKBACK + HORIZON
                    ]
                )

    return (
        np.asarray(X, dtype="float32"),
        np.asarray(y, dtype="float32")
    )


X_train, y_train = create_sequences(train)

X_val, y_val = create_sequences(validation)

X_test, y_test = create_sequences(test)

print("\nSequence shapes:")

print("X_train:", X_train.shape)
print("y_train:", y_train.shape)

print("X_val:", X_val.shape)
print("y_val:", y_val.shape)

print("X_test:", X_test.shape)
print("y_test:", y_test.shape)

if min(len(X_train), len(X_val), len(X_test)) == 0:

    raise ValueError(
        "Not enough continuous hourly sequences"
    )

# =====================================
# STEP 9: Build GRU model
# =====================================

model = Sequential([

    Input(shape=(
        LOOKBACK,
        X_train.shape[2]
    )),

    GRU(64, return_sequences=True),

    Dropout(0.2),

    GRU(32),

    Dropout(0.2),

    Dense(32, activation="relu"),

    Dense(HORIZON)
])

model.compile(
    optimizer="adam",
    loss="mse",
    metrics=["mae"]
)

model.summary()

# =====================================
# STEP 10: Train GRU model
# =====================================

early_stop = EarlyStopping(
    monitor="val_loss",
    patience=5,
    restore_best_weights=True
)

history = model.fit(

    X_train,
    y_train,

    validation_data=(X_val, y_val),

    epochs=30,

    batch_size=128,

    callbacks=[early_stop],

    verbose=1
)

print("\nGRU training completed!")

# =====================================
# STEP 11: Generate predictions
# =====================================

predictions = model.predict(
    X_test,
    batch_size=256
)

actual = target_scaler.inverse_transform(
    y_test.reshape(-1, 1)
).reshape(-1, HORIZON)

predicted = target_scaler.inverse_transform(
    predictions.reshape(-1, 1)
).reshape(-1, HORIZON)

predicted = np.maximum(predicted, 0)

# =====================================
# STEP 12: Evaluate GRU
# =====================================

mae = mean_absolute_error(
    actual.flatten(),
    predicted.flatten()
)

rmse = np.sqrt(
    mean_squared_error(
        actual.flatten(),
        predicted.flatten()
    )
)

# Exclude zero loads from MAPE
mask = actual > 0

mape = (
    np.mean(
        np.abs(
            (actual[mask] - predicted[mask])
            / actual[mask]
        )
    ) * 100
    if mask.any() else None
)

r2 = r2_score(
    actual.flatten(),
    predicted.flatten()
)

print("\nGRU MODEL PERFORMANCE")

print("MAE:", mae)
print("RMSE:", rmse)
print("MAPE:", mape)
print("R2 Score:", r2)

# Validation MAE for model comparison
val_predictions = model.predict(
    X_val, batch_size=256
)

val_actual = target_scaler.inverse_transform(
    y_val.reshape(-1, 1)
).flatten()

val_predicted = target_scaler.inverse_transform(
    val_predictions.reshape(-1, 1)
).flatten()

val_predicted = np.maximum(val_predicted, 0)

val_mae = mean_absolute_error(
    val_actual, val_predicted
)

print("Validation MAE:", val_mae)

# Daily baseline: repeat previous 24 hours
load_index = features.index("load_kw")

baseline_scaled = X_test[
    :, -HORIZON:, load_index
]

baseline = (
    baseline_scaled - feature_scaler.min_[load_index]
) / feature_scaler.scale_[load_index]

baseline_mae = mean_absolute_error(
    actual.flatten(),
    baseline.flatten()
)

print("Daily baseline MAE:", baseline_mae)

# =====================================
# STEP 13: Save model and scalers
# =====================================

model.save(models / "gru.keras")

joblib.dump(
    feature_scaler,
    models / "feature_scaler.joblib"
)

joblib.dump(
    target_scaler,
    models / "target_scaler.joblib"
)

joblib.dump(
    medians,
    models / "medians.joblib"
)

# Save evaluation metrics
metrics = {
    "model": "GRU",
    "MAE": float(mae),
    "RMSE": float(rmse),
    "MAPE": float(mape) if mape is not None else None,
    "R2": float(r2),
    "validation_MAE": float(val_mae),
    "baseline_MAE": float(baseline_mae),
    "training_sequences": len(X_train),
    "validation_sequences": len(X_val),
    "testing_sequences": len(X_test)
}

with open(models / "metrics.json", "w") as f:
    json.dump(metrics, f, indent=4)

# Save model configuration
metadata = {
    "features": features,
    "feeders": [str(f) for f in feeders],
    "target": TARGET,
    "lookback": LOOKBACK,
    "horizon": HORIZON
}

with open(models / "config.json", "w") as f:
    json.dump(metadata, f, indent=4)

# =====================================
# STEP 14: Save example predictions
# =====================================

result = pd.DataFrame({

    "hour_ahead": range(1, HORIZON + 1),

    "actual_load_kw": actual[0],

    "predicted_load_kw": predicted[0]
})

result.to_csv(
    models / "forecast_example.csv",
    index=False
)

print("\nGRU Example Predictions:")
print(result)

# =====================================
# STEP 15: Training loss graph
# =====================================

plt.figure(figsize=(10, 5))

plt.plot(
    history.history["loss"],
    label="Training Loss"
)

plt.plot(
    history.history["val_loss"],
    label="Validation Loss"
)

plt.xlabel("Epoch")
plt.ylabel("Loss")
plt.title("GRU Training and Validation Loss")

plt.legend()
plt.tight_layout()

plt.savefig(models / "training_loss.png")
plt.close()

# =====================================
# STEP 16: Actual vs predicted graph
# =====================================

plt.figure(figsize=(12, 6))

plt.plot(
    range(1, HORIZON + 1),
    actual[0],
    label="Actual Load",
    marker="o"
)

plt.plot(
    range(1, HORIZON + 1),
    predicted[0],
    label="Predicted Load",
    marker="x"
)

plt.xlabel("Forecast Hour")
plt.ylabel("Electricity Load (kW)")
plt.title("GRU Actual vs Predicted Load")

plt.legend()
plt.tight_layout()

plt.savefig(models / "forecast.png")
plt.close()

print("\nGRU model and all results saved successfully!")
