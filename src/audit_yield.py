"""Read-only evaluation. Run python -m src.audit_yield from the project root."""
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.pipeline import make_pipeline
from sklearn.tree import DecisionTreeRegressor
from xgboost import XGBRegressor
from .preprocessing import CSV, CAT, KEY, FEATURES, TARGET, dataset, split_data, transformer
from .predict import load_model


def evaluate(train, test, chronological):
    print("Train/test", len(train), len(test))
    for keys in [FEATURES + [TARGET], FEATURES, KEY, CAT, ["Area", "Year"]]:
        matched = test.merge(train[keys].drop_duplicates(), on=keys)
        print(keys, "test rows with training match", len(matched))
    latest = train.groupby(CAT).Year.max().rename("latest")
    check = test.join(latest, on=CAT)
    print("Later training year for same pair", (check.latest > check.Year).sum())
    models = {
        "Linear Regression": LinearRegression(),
        "Decision Tree": DecisionTreeRegressor(random_state=42),
        "Random Forest": RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=4),
        "XGBoost": XGBRegressor(n_estimators=200, learning_rate=.1, max_depth=6,
                               subsample=.8, random_state=42, n_jobs=4),
    }
    predictions = pd.DataFrame(index=test.index)
    for name, estimator in models.items():
        pipe = make_pipeline(transformer(), estimator)
        pipe.fit(train[FEATURES], train[TARGET])
        predictions[name] = pipe.predict(test[FEATURES])
    if not chronological:
        predictions["Saved pipeline"] = load_model().predict(test[FEATURES])

    # Exact calendar lag. Rolling evaluation assumes each prior harvest has been published.
    def lag(source):
        prior = source[KEY + [TARGET]].copy()
        prior["Year"] += 1
        return test.join(prior.set_index(KEY)[TARGET].rename("lag"), on=KEY)["lag"]

    def scores(title, frame):
        actual = test.loc[frame.index, TARGET]
        print(title, len(frame))
        for name, pred in frame.items():
            print(name, f"{r2_score(actual, pred):.6f} {mean_absolute_error(actual, pred):.2f} "
                        f"{root_mean_squared_error(actual, pred):.2f}")

    scores("All test rows", predictions)
    predictions["Previous year"] = lag(pd.concat([train, test]) if chronological else train)
    print("Lag coverage", predictions["Previous year"].groupby(test.Year).agg(["count","size"]).tail(3))
    scores("Matched rows", predictions.dropna())
    if chronological:
        predictions["Last training yield"] = test.join(
            train.sort_values("Year").groupby(CAT)[TARGET].last().rename("last"), on=CAT)["last"]
        scores("Fixed origin", predictions.drop(columns="Previous year").dropna())
        scores("First test year", predictions.loc[test.Year == test.Year.min()].dropna())


if __name__ == "__main__":
    data, audit = dataset()
    print(audit)
    raw = pd.read_csv(CSV).drop_duplicates()
    print("Distinct rows", len(raw), "varying fields per harvest",
          (raw.groupby(KEY).nunique() > 1).sum())
    print(sorted(data.Year.unique().tolist()))
    train, test, _ = split_data(data)
    evaluate(train, test, False)
    cutoff = sorted(data.Year.unique())[-3]
    evaluate(data[data.Year < cutoff], data[data.Year >= cutoff], True)
