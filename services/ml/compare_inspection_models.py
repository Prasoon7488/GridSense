"""Evaluate inspection models on later dates and previously unseen test meters."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def evaluate(readings_path, labels_path, budget):
    readings = pd.read_csv(readings_path, usecols=["meter_id","reading_ts","value","sanctioned_kw"])
    readings["reading_ts"] = pd.to_datetime(readings.reading_ts, utc=True, errors="coerce")
    readings = readings.drop_duplicates(["meter_id","reading_ts"]).set_index(["meter_id","reading_ts"])
    labels = pd.read_csv(labels_path)
    labels = labels[labels.outcome.isin(["confirmed","false_positive","no_issue"])].copy()
    labels["decision"] = pd.to_datetime(labels.inspected_on).dt.tz_localize("Asia/Kolkata")
    for lag in (1,24):
        keys = pd.MultiIndex.from_arrays([labels.meter_id, labels.decision-pd.Timedelta(hours=lag)])
        sample = readings.reindex(keys)
        labels[f"lag{lag}"] = sample.value.to_numpy()
        if lag == 1:
            labels["capacity"] = sample.sanctioned_kw.to_numpy()
    labels = labels.dropna(subset=["lag1","lag24"])
    labels["change"] = (labels.lag1-labels.lag24).abs()
    labels["ratio"] = labels.lag1 / labels.capacity.where(labels.capacity>0)
    days = sorted(labels.decision.unique())
    if len(days)<2:
        raise ValueError("At least two inspection dates with preceding readings are required.")
    cutoff = days[min(len(days)-1,int(len(days)*0.7))]
    test = labels[labels.decision>=cutoff].copy()
    train = labels[(labels.decision<cutoff) & ~labels.meter_id.isin(test.meter_id)]
    y = train.outcome.eq("confirmed")
    if y.nunique()<2:
        raise ValueError("Training cohort needs both confirmed and negative inspection outcomes. Supply broader historical readings.")
    features = ["lag1","lag24","change","ratio"]
    x, xt = train[features], test[features]
    detector = make_pipeline(SimpleImputer(),IsolationForest(random_state=42)).fit(x)
    classifier = make_pipeline(SimpleImputer(),StandardScaler(),LogisticRegression(class_weight="balanced",random_state=42)).fit(x,y)
    raw = {"reference_rule": ((test.ratio>1.5)|(test.lag1<0)).astype(float),
           "isolation_forest": -detector.score_samples(xt),
           "inspection_classifier": classifier.predict_proba(xt)[:,1]}
    raw["blend"] = (pd.Series(np.asarray(raw["isolation_forest"])).rank(pct=True).to_numpy()
                    + pd.Series(raw["inspection_classifier"]).rank(pct=True).to_numpy())/2
    truth = test.outcome.eq("confirmed").to_numpy()
    report = {}
    for name,scores in raw.items():
        top = np.argsort(-np.asarray(scores),kind="stable")[:budget]
        report[name] = {"precision_at_budget":float(truth[top].mean()),
                        "average_precision":float(average_precision_score(truth,scores)) if truth.any() else None}
    return {"training_inspections":len(train),"test_inspections":len(test),"confirmed_in_test":int(truth.sum()),
            "test_from":str(cutoff),"budget":budget,"metrics":report}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--readings",type=Path,default=Path("data/gold/ml_test_labelled.csv"))
    parser.add_argument("--labels",type=Path,default=Path("data/gold/inspection_labels.csv"))
    parser.add_argument("--budget",type=int,default=5)
    args = parser.parse_args()
    if args.budget<1: parser.error("budget must be positive")
    print(json.dumps(evaluate(args.readings,args.labels,args.budget),indent=2))
