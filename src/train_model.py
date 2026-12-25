"""Train from the project root with python -m src.train_model."""
import json
import joblib
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import seaborn as sns
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import KFold, StratifiedKFold, cross_val_score
from sklearn.pipeline import make_pipeline
from sklearn.tree import DecisionTreeRegressor
from xgboost import XGBRegressor
from .preprocessing import ROOT, FEATURES, TARGET, MODEL, LABELS, dataset, transformer, split_data

REPORTS = ROOT / "reports"


def importance(pipe):
    encoder = pipe[0].named_transformers_["category"]
    weights = pipe[-1].feature_importances_
    # The transformer emits area indicators, crop indicators, then numeric inputs.
    cuts = np.cumsum([len(values) for values in encoder.categories_])
    area, crop, numeric = np.split(weights, cuts)
    return dict(zip(LABELS, [float(area.sum()), float(crop.sum()), *numeric.tolist()]))


def train():
    import sklearn
    data, _ = dataset()
    original, audit = dataset(ROOT / "yield_df.csv")
    pd.testing.assert_frame_equal(data, original)
    audit["sklearn"] = sklearn.__version__
    print(audit, data[TARGET].describe(), flush=True)
    REPORTS.mkdir(exist_ok=True)
    MODEL.parent.mkdir(exist_ok=True)
    train, test, stratify = split_data(data)
    x, y = train[FEATURES], train[TARGET]
    if y.nunique() < 2 or test[TARGET].nunique() < 2:
        raise ValueError("Both splits need varied yield values.")
    folds = None
    if len(train) >= 10:
        splitter = StratifiedKFold if train.Item.value_counts().min() >= 5 else KFold
        folds = list(splitter(5, shuffle=True, random_state=42).split(x, train.Item))
    algorithms = {
        "Linear Regression": LinearRegression(),
        "Decision Tree": DecisionTreeRegressor(random_state=42),
        "Random Forest": RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=4),
        "XGBoost": XGBRegressor(n_estimators=200, learning_rate=.1, max_depth=6,
                                subsample=.8, random_state=42, n_jobs=4),
    }
    rows = []
    best_score = -np.inf
    for name, algorithm in algorithms.items():
        pipe = make_pipeline(transformer(), algorithm)
        cv = cross_val_score(pipe, x, y, scoring="r2", cv=folds, error_score="raise").mean() if folds else None
        pipe.fit(x, y)
        pred = pipe.predict(test[FEATURES])
        actual = test[TARGET]
        score = r2_score(actual, pred)
        rows.append({"Model": name, "R2": score, "MAE": mean_absolute_error(actual, pred),
                     "RMSE": root_mean_squared_error(actual, pred), "CV R2": cv})
        print(rows[-1], flush=True)
        if name == "Random Forest":
            weights = importance(pipe)
        if (cv if cv is not None else score) > best_score:
            best_score, best = (cv if cv is not None else score), pipe

    table = pd.DataFrame(rows).sort_values("CV R2", ascending=False)
    table.to_csv(REPORTS / "metrics.csv", index=False)
    audit.update(training=len(train), testing=len(test), stratified=stratify is not None)
    (REPORTS / "audit.json").write_text(json.dumps(audit, indent=2))
    (REPORTS / "importance.json").write_text(json.dumps(weights, indent=2))
    for metric in ["R2", "MAE", "RMSE"]:
        fig, ax = plt.subplots(figsize=(7, 3), layout="constrained")
        sns.barplot(data=table, x=metric, y="Model", color="#237955", ax=ax)
        ax.set_xlabel("Test R²" if metric == "R2" else metric + " (hg/ha)")
        fig.savefig(REPORTS / f"{metric}.png", dpi=150)
        plt.close(fig)
    tmp = MODEL.with_suffix(".tmp")
    joblib.dump(best, tmp, compress=3)
    np.testing.assert_allclose(joblib.load(tmp).predict(test[FEATURES]), best.predict(test[FEATURES]))
    tmp.replace(MODEL)
    print("Verified", MODEL, table.iloc[0].Model)


if __name__ == "__main__":
    try:
        train()
    except (OSError, ValueError) as error:
        raise SystemExit(str(error))
