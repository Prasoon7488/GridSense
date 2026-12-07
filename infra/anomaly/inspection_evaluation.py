"""Score inspected meters with pre-inspection evidence and report labelled-cohort ranks."""
import argparse
import json
from pathlib import Path

import pandas as pd
from fastapi import HTTPException
from sklearn.metrics import average_precision_score

from services.ml import main as api


def evaluate():
    inspections = pd.read_csv(api.root / "data/raw/inspections.csv")
    scored = []
    # Evaluate one decision per inspection at local midnight. The API uses only earlier readings.
    api.model.set_params(classifier__n_jobs=1)
    for row in inspections.itertuples():
        date = pd.Timestamp(row.inspected_on).date()
        try:
            result = api.predict(row.meter_id, date, 0)
        except HTTPException as error:
            if error.status_code in (400, 404):
                continue
            raise
        scored.append({"inspection": row.inspection_id, "meter": row.meter_id,
                       "date": row.inspected_on, "score": result["anomaly_score"],
                       "confirmed": int(row.outcome == "confirmed")})
    cohort = pd.DataFrame(scored).sort_values(["score", "meter"], ascending=[False, True])
    total = int(cohort.confirmed.sum())
    summary = {"inspections": len(inspections), "scored": len(cohort), "confirmed": total,
               "unscored": len(inspections) - len(cohort)}
    if 0 < total < len(cohort):
        summary["average_precision"] = average_precision_score(cohort.confirmed, cohort.score)
        summary["positive_rate"] = total / len(cohort)
        for k in (3, 5, 10):
            if k <= len(cohort):
                hits = int(cohort.head(k).confirmed.sum())
                summary[f"precision_at_{k}"] = hits / k
                summary[f"recall_at_{k}"] = hits / total
    return {"summary": summary, "ranking": cohort.to_dict("records")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    args.output.write_text(json.dumps(evaluate(), indent=2), encoding="utf-8")
