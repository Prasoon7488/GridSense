"""Score inspected meters with pre-inspection evidence and report labelled-cohort ranks."""
import argparse
import json
from pathlib import Path

import pandas as pd
from fastapi import HTTPException
from sklearn.metrics import average_precision_score

from services.ml import main as api


def evaluate(inspections_path):
    inspections = pd.read_csv(inspections_path)
    start = api.data.reading_ts.min()
    end = api.data.reading_ts.max()
    decisions = pd.to_datetime(inspections.inspected_on).dt.tz_localize(api.timezone)
    eligible = inspections[decisions.between(start, end)]
    skipped = []
    scored = []
    # Evaluate one decision per inspection at local midnight. The API uses only earlier readings.
    api.model.set_params(classifier__n_jobs=1)
    for row in eligible.itertuples():
        date = pd.Timestamp(row.inspected_on).date()
        try:
            result = api.predict(row.meter_id, date, 0)
        except HTTPException as error:
            if error.status_code in (400, 404):
                skipped.append({"inspection": row.inspection_id, "reason": error.detail})
                continue
            raise
        scored.append({"inspection": row.inspection_id, "meter": row.meter_id,
                       "date": row.inspected_on, "score": result["anomaly_score"],
                       "confirmed": int(row.outcome == "confirmed")})
    cohort = pd.DataFrame(scored, columns=["inspection", "meter", "date", "score", "confirmed"]).sort_values(["score", "meter"], ascending=[False, True])
    total = int(cohort.confirmed.sum())
    summary = {"inspections": len(inspections), "scored": len(cohort), "confirmed": total,
               "eligible": len(eligible), "outside_test_window": len(inspections) - len(eligible),
               "eligible_unscored": len(skipped)}
    if 0 < total < len(cohort):
        summary["average_precision"] = average_precision_score(cohort.confirmed, cohort.score)
        summary["positive_rate"] = total / len(cohort)
        for k in (3, 5, 10):
            if k <= len(cohort):
                hits = int(cohort.head(k).confirmed.sum())
                summary[f"precision_at_{k}"] = hits / k
                summary[f"recall_at_{k}"] = hits / total
    return {"summary": summary, "test_window": [start.isoformat(), end.isoformat()],
            "eligible_unscored": skipped, "ranking": cohort.to_dict("records")}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--inspections", type=Path, default=api.root / "data/gold/inspection_labels.csv")
    args = parser.parse_args()
    args.output.write_text(json.dumps(evaluate(args.inspections), indent=2), encoding="utf-8")
