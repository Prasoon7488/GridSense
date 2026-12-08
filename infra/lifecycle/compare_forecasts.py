"""Compare day-ahead forecasts at daily midnight cutoffs using available gold data."""
import json

import numpy as np
import pandas as pd
from fastapi import HTTPException
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from services.dl import main as api


def compare():
    rows = []
    for feeder, group in api.data.groupby("feeder_id"):
        if feeder not in api.feeders:
            continue
        load = group.drop_duplicates("timestamp").set_index("timestamp").load_kw.sort_index()
        frame = pd.DataFrame({"actual": load, "yesterday": load.shift(freq="1D"),
                              "last_week": load.shift(freq="7D")}).dropna()
        hour = frame.index.hour
        frame["hour_sin"] = np.sin(2 * np.pi * hour / 24)
        frame["hour_cos"] = np.cos(2 * np.pi * hour / 24)
        frame["weekend"] = frame.index.day_of_week >= 5
        for origin in pd.date_range("2024-07-01", load.index.max().date(), freq="D",
                                    tz="Asia/Kolkata"):
            past = frame.loc[frame.index < origin]
            day = frame.reindex(pd.date_range(origin, periods=24, freq="h"))
            if past.empty or day.isna().any().any():
                continue
            try:
                forecast = api.forecast(feeder, origin.date())
            except HTTPException as exc:
                if exc.status_code == 400:
                    continue
                raise
            ridge = make_pipeline(StandardScaler(), Ridge(alpha=1.0))
            ridge.fit(past.drop(columns="actual"), past.actual)
            predictions = {"ridge": ridge.predict(day.drop(columns="actual")),
                           "GRU": [p["predicted_load_kw"] for p in forecast["predictions"]],
                           "yesterday": day.yesterday, "last_week": day.last_week}
            for method, values in predictions.items():
                errors = np.abs(np.asarray(values) - day.actual.to_numpy())
                rows.append({"method": method, "feeder": feeder, "origin": str(origin.date()),
                             "mae_kw": float(errors.mean()), "actual_sum": float(day.actual.sum())})
    results = pd.DataFrame(rows)
    summary = {}
    for name, group in results.groupby("method"):
        origins = group.groupby("origin").mae_kw.mean()
        summary[name] = {"mae_kw": group.mae_kw.mean(), "wape": 24 * group.mae_kw.sum() / group.actual_sum.sum(),
                         "origin_mae_std_kw": origins.std(), "origins": len(origins),
                         "feeder_days": len(group)}
    return {"summary": summary, "feeder_days": rows}


if __name__ == "__main__":
    from pathlib import Path
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(compare(), indent=2), encoding="utf-8")
