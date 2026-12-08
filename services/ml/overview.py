"""Rolling anomaly indicators and inspection-capacity ranking."""
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def inspection_probability(data, rows, when, labels):
    labels = labels[labels.outcome.isin(["confirmed", "false_positive", "no_issue"])].copy()
    labels["decision"] = pd.to_datetime(labels.inspected_on).dt.tz_localize(when.tz)
    labels = labels[labels.decision < when]
    indexed = data.set_index(["meter_id", "reading_ts"])
    for hours in (1, 24):
        keys = pd.MultiIndex.from_arrays([labels.meter_id, labels.decision - pd.Timedelta(hours=hours)])
        labels[str(hours)] = indexed.value.reindex(keys).to_numpy()
    labels = labels.dropna(subset=["1", "24"])
    labels["target"] = labels.outcome.eq("confirmed")
    result = pd.Series(np.nan, index=rows.index)
    # Hold each target meter out of its own training data.
    for held_out, meters in rows.groupby(rows.index.map(lambda m: m if m in set(labels.meter_id) else "")).groups.items():
        train = labels[labels.meter_id != held_out]
        candidates = rows.loc[meters, ["1", "24"]].dropna()
        if train.target.nunique() == 2 and len(candidates):
            model = make_pipeline(StandardScaler(), LogisticRegression(class_weight="balanced", random_state=42))
            model.fit(train[["1","24"]], train.target)
            result.loc[candidates.index] = model.predict_proba(candidates)[:,1]
    return result


def overview(data, feeder, when, labels):
    roster = data[data.feeder_id == feeder]
    rows = roster.drop_duplicates("meter_id").set_index("meter_id")[["category"]].copy()
    history = roster[(roster.reading_ts < when) & (roster.reading_ts >= when-pd.Timedelta(days=35))].copy()
    history = history[~history.quality.fillna("").str.contains("estimat", case=False) & history.value.ge(0)]
    week = history[history.reading_ts >= when-pd.Timedelta(days=7)]
    previous = history[history.reading_ts < when-pd.Timedelta(days=7)]
    group = week.groupby("meter_id")
    mean = group.value.mean()
    rows["load_factor"] = mean / group.value.max()
    hours = week.reading_ts.dt.hour
    rows["night_day_ratio"] = week[hours<=5].groupby("meter_id").value.mean() / week[hours.between(10,17)].groupby("meter_id").value.mean()
    rows["week_change"] = mean / previous.groupby("meter_id").value.mean() - 1
    rows["mean"] = mean
    peers = rows.groupby("category")["mean"]
    rows["peer_z"] = (rows["mean"]-peers.transform("mean")) / peers.transform("std")
    for meter, samples in group:
        samples = samples.sort_values("reading_ts")
        zero = samples.value.le(0.001)
        segments = (~zero | samples.reading_ts.diff().ne(pd.Timedelta(hours=1))).cumsum()
        rows.loc[meter,"zero_streak_max"] = zero.groupby(segments).sum().max()
        rows.loc[meter,"feeder_corr"] = samples.value.corr(samples.feeder_load_kw)
        paired = samples[["temp","value"]].dropna()
        if paired.temp.var() > 0:
            rows.loc[meter,"temp_sensitivity"] = paired.temp.cov(paired.value)/paired.temp.var()
    # Hourly kW over a one-hour interval equals kWh. Require complete feeder coverage.
    balance = week.groupby("reading_ts").agg(count=("meter_id","nunique"), total=("value","sum"), load=("feeder_load_kw","first"))
    balance = balance[(balance["count"]==len(rows)) & balance.load.gt(0)]
    rows["energy_balance_gap"] = 1-balance.total.sum()/balance.load.sum() if len(balance) else np.nan
    for lag in (1,24):
        rows[str(lag)] = history[history.reading_ts==when-pd.Timedelta(hours=lag)].set_index("meter_id").value
    cols = ["load_factor","night_day_ratio","zero_streak_max","week_change","peer_z","feeder_corr","temp_sensitivity","energy_balance_gap"]
    values = rows.reindex(columns=cols).replace([np.inf,-np.inf],np.nan)
    grouped = values.groupby(rows.category)
    deviation = (values-grouped.transform("median")).abs()/grouped.transform("std").replace(0,np.nan)
    rows["peer_score"] = deviation.mean(axis=1)
    rows["inspection_score"] = inspection_probability(data, rows, when, labels)
    ranks = rows[["peer_score","inspection_score"]].rank(pct=True)
    rows["score"] = ranks.mean(axis=1).where(rows.peer_score.notna())
    rows = rows.sort_values(["score","meter_id"],ascending=[False,True])
    def number(v): return round(float(v),4) if pd.notna(v) and np.isfinite(v) else None
    return [{"meter_id":m,"category":r.category,"score":number(r.score),"peer_score":number(r.peer_score),
             "inspection_score":number(r.inspection_score),"features":{c:number(values.loc[m,c]) for c in cols},
             "reasons":deviation.loc[m].dropna().nlargest(2).index.tolist()} for m,r in rows.iterrows()]
