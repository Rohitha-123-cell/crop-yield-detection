"""Train and evaluate the verified national model on disjoint calendar years."""
import json
import joblib
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import r2_score, mean_absolute_error, root_mean_squared_error
from sklearn.pipeline import make_pipeline
from .preprocessing import ROOT, FEATURES, TARGET, NUM, LABELS, EXTRA_MODEL, transformer, expanded_data


def scores(y, pred):
    return dict(R2=r2_score(y, pred), MAE=mean_absolute_error(y, pred),
                RMSE=root_mean_squared_error(y, pred))


def train():
    data, _ = expanded_data()
    cutoff = sorted(data.Year.unique())[-3]
    train, test = data[data.Year < cutoff], data[data.Year >= cutoff]
    assert TARGET not in FEATURES and train.Year.max() < test.Year.min()
    pipe = make_pipeline(transformer(), RandomForestRegressor(
        random_state=42, n_estimators=50, max_depth=55, min_samples_leaf=2, n_jobs=4))
    pipe.fit(train[FEATURES], train[TARGET])
    pred = pipe.predict(test[FEATURES])
    metrics = dict(train=len(train), test=len(test), cutoff=int(cutoff),
                   **scores(test[TARGET], pred))
    previous = data[["Area","Item","Year",TARGET]].copy()
    previous.Year += 1
    matched = test.assign(pred=pred).merge(previous, on=["Area","Item","Year"],suffixes=("","_prev"),validate="1:1")
    metrics["paired"] = dict(n=len(matched), model=scores(matched[TARGET],matched.pred),
                             previous_year=scores(matched[TARGET],matched[TARGET+"_prev"]))
    print(metrics, flush=True)
    pipe.training_bounds = train[NUM].agg(["min","max"])
    pipe.dataset_sha256 = json.loads((ROOT/"reports/validation.json").read_bytes())["dataset_sha256"]
    metrics["dataset_sha256"] = pipe.dataset_sha256
    cuts = np.cumsum([len(v) for v in pipe[0].named_transformers_["category"].categories_])
    area, crop, nums = np.split(pipe[-1].feature_importances_, cuts)
    metrics["importance"] = dict(zip(LABELS,[area.sum(),crop.sum(),*nums],strict=True))
    tmp = EXTRA_MODEL.with_suffix(".tmp")
    joblib.dump(pipe, tmp, compress=3)
    np.testing.assert_allclose(joblib.load(tmp).predict(test[FEATURES]), pred)
    tmp.replace(EXTRA_MODEL)
    (ROOT/"reports/verified.json").write_text(json.dumps(metrics,indent=2))


if __name__ == "__main__":
    train()
