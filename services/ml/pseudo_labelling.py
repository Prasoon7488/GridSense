import pandas as pd
import numpy as np
from pathlib import Path

root = Path(__file__).resolve().parents[2]
gold = root / "data" / "gold"

# Generate pseudo-labels
def generate_labels(df):

    value = pd.to_numeric(
        df["value"], errors="coerce"
    ).replace([np.inf, -np.inf], np.nan)

    capacity = pd.to_numeric(
        df["sanctioned_kw"], errors="coerce"
    )

    # Rule 1: Negative consumption
    negative = value < 0

    # Rule 2: Missing consumption
    missing = value.isna()

    # Rule 3: Excessive consumption
    overload = (
        (capacity > 0) &
        (value > capacity * 1.5)
    )

    # Generate target column
    df["anomaly"] = (
        negative | missing | overload
    ).astype(int)

    # Generate anomaly explanation
    df["anomaly_reason"] = np.select(
        [negative, missing, overload],
        [
            "Negative consumption",
            "Missing consumption",
            "Excessive consumption"
        ],
        default="No rule triggered"
    )

    return df


# Process training and testing datasets
files = [
    ("ml_train_merged.csv", "ml_train_labelled.csv"),
    ("ml_test.csv", "ml_test_labelled.csv")
]

for input_file, output_file in files:

    df = pd.read_csv(gold / input_file)

    print("\nProcessing:", input_file)
    print("Original shape:", df.shape)

    df = generate_labels(df)

    print("\nAnomaly distribution:")
    print(df["anomaly"].value_counts())

    print("\nAnomaly percentage:")
    print(df["anomaly"].value_counts(
        normalize=True
    ) * 100)

    print("\nAnomaly reasons:")
    print(df["anomaly_reason"].value_counts())

    print("\nMissing target values:")
    print(df["anomaly"].isna().sum())

    df.to_csv(gold / output_file, index=False)

    print("Saved:", output_file)

    del df

print("\nPseudo-labeling completed!")