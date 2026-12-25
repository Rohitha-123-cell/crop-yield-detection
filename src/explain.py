"""Explain a saved estimate using its original inputs."""
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from .preprocessing import FEATURES, LABELS, MODEL, NUM, TARGET, EXTRA_MODEL, EXTRA_NAME
from .insights import chart


def inputs(row):
    return tuple(row[key] for key in ("country", "crop", "year", "rain", "pesticides", "temp"))


def transformed(model, values):
    x = model[0].transform(pd.DataFrame([values], columns=FEATURES))
    return x.toarray() if hasattr(x, "toarray") else x


@st.cache_data(max_entries=64)
def contributions(_model, version, values):
    if hasattr(_model, "training_bounds"):
        return grouped_shap(_model, values)
    import shap
    x = transformed(_model, values)
    if isinstance(_model[-1], LinearRegression):
        from .preprocessing import dataset, split_data
        train, _, _ = split_data(dataset()[0])
        explainer = shap.LinearExplainer(_model[-1], _model[0].transform(train[FEATURES]))
    else:
        explainer = shap.TreeExplainer(_model[-1])
    effects = explainer.shap_values(x)[0].reshape(-1)
    # Sum all category indicators, including effects from indicators set to zero.
    encoder = _model[0].named_transformers_["category"]
    cuts = np.cumsum([len(items) for items in encoder.categories_])
    country, crop, numeric = np.split(effects, cuts)
    return float(np.ravel(explainer.expected_value)[0]), np.array([country.sum(), crop.sum(), *numeric])


def why(model, row):
    st.subheader("Why this prediction?")
    with st.spinner("Calculating SHAP contributions…"):
        path = EXTRA_MODEL if row["model"] == EXTRA_NAME else MODEL
        base, effects = contributions(model, path.stat().st_mtime_ns, inputs(row))
    if not np.isclose(base + effects.sum(), row["yield_hg"], atol=.01, rtol=1e-6):
        st.warning("The current model does not reproduce this saved estimate.")
        return
    st.write(f"Model baseline **{base:,.2f}** → saved estimate **{row['yield_hg']:,.2f} hg/ha**")
    order = np.argsort(abs(effects))
    fig = go.Figure(go.Bar(x=effects[order], y=np.array(LABELS)[order], orientation="h",
                           marker_color=["#00d68f" if v >= 0 else "#ffd479" for v in effects[order]],
                           hovertemplate="%{y} · %{x:+,.2f} hg/ha<extra></extra>"))
    fig.update_xaxes(title="SHAP contribution (hg/ha)", zerolinecolor="#f2fff7")
    chart(fig)
    st.caption("Green raises the estimate and gold lowers it. SHAP describes the model, not cause and effect.")


def tree_range(model, row):
    forest = model[-1]
    if not isinstance(forest, RandomForestRegressor):
        return
    x = transformed(model, inputs(row))
    predictions = [tree.predict(x)[0] for tree in forest.estimators_]
    low, high = np.percentile(predictions, [10, 90])
    st.write(f"**Tree spread · {low:,.2f}–{high:,.2f} hg/ha**")
    st.caption(f"10th to 90th percentile of {len(predictions)} tree predictions. "
               "This shows disagreement between trees. Actual yields can fall outside it. "
               "It is not a confidence interval or guarantee.")


def nearest(data, row):
    earlier = data[(data.Item == row["crop"]) & (data.Year < row["year"])].copy()
    if earlier.empty:
        return earlier
    # Standardize the four inputs using the candidate set. Yield is excluded.
    scale = earlier[NUM].std(ddof=0).replace(0, 1)
    delta = (earlier[NUM] - list(inputs(row)[2:])) / scale
    earlier["Distance"] = np.sqrt(delta.pow(2).sum(axis=1))
    return earlier.nsmallest(5, "Distance")


def similar(data, row):
    from .reports import show_table
    st.subheader("Similar Past Harvests")
    st.caption("Closest earlier harvests of this crop across countries. Lower distance means "
               "closer year, rainfall, pesticide usage and temperature after scaling.")
    matches = nearest(data, row)
    if matches.empty:
        st.info("No earlier observations for this crop.")
        return
    show_table(matches[["Area", "Item", *NUM, TARGET, "Distance"]].rename(columns={
        "Item":"Crop", NUM[1]:"Rainfall (mm)", NUM[2]:"Pesticides (t)",
        NUM[3]:"Temperature (°C)", TARGET:"Recorded hg/ha"}))


def grouped_shap(model, values):
    """Exact six-feature Shapley sum over a fixed sample of earlier training data."""
    from math import comb
    from .preprocessing import expanded_data
    if hasattr(model, "dataset_sha256"):
        data, _ = expanded_data()
    else:
        data = pd.read_csv(MODEL.parents[1]/"backups/pre_verified/harvests.csv")
    train = data[data.Year <= model.training_bounds.loc["max", "Year"]]
    background = train[FEATURES].sample(n=min(64, len(train)), random_state=42)
    n = len(FEATURES)
    # All masks are evaluated in one call. Never split a one-hot group.
    frames = []
    for mask in range(1 << n):
        frame = background.copy()
        for j, column in enumerate(FEATURES):
            if mask & (1 << j):
                frame[column] = values[j]
        frames.append(frame)
    means = model.predict(pd.concat(frames, ignore_index=True)).reshape(1 << n, -1).mean(axis=1)
    effects = np.zeros(n)
    for j in range(n):
        bit = 1 << j
        for mask in range(1 << n):
            if not mask & bit:
                effects[j] += (means[mask | bit] - means[mask]) / (n * comb(n-1, mask.bit_count()))
    return means[0], effects
