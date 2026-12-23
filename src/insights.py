"""Historical summaries and interactive charts."""
import json
from .ui import theme
import pandas as pd

import streamlit as st
from .preprocessing import NUM, TARGET, LABELS, ROOT
import plotly.graph_objects as go
from .reports import table, show_table

REPORTS = ROOT / "reports"
GREEN = "#00D68F"


def chart(fig, height=285):
    fig.update_layout(template="none", height=height, paper_bgcolor="rgba(0,0,0,0)",
                      plot_bgcolor="#103B2C", font=dict(color="#F2FFF7", size=14),
                      hoverlabel=dict(bgcolor="#B8FF65", font_color="#071B14"),
                      margin=dict(l=8, r=15, t=12, b=12), showlegend=False)
    fig.update_xaxes(gridcolor="#ffffff20", automargin=True)
    fig.update_yaxes(automargin=True)
    st.plotly_chart(fig, theme=None, config={"displaylogo": False})


def bars(series, unit, digits=2):
    fig = go.Figure(go.Bar(x=series.tolist(), y=series.index.tolist(), orientation="h",
                           marker_color=GREEN,
                           hovertemplate="%{y}<br>%{x:,." + str(digits) + "f} " + unit + "<extra></extra>"))
    fig.update_yaxes(autorange="reversed", type="category")
    fig.update_xaxes(title=unit)
    chart(fig, max(240, len(series)*35+60))


def trend(data):
    st.subheader("Average yield by harvest year")
    means = data.groupby("Year")[TARGET].mean()
    fig = go.Figure(go.Scatter(x=means.index.tolist(), y=means.tolist(), mode="lines+markers",
                               line_color=GREEN, hovertemplate="%{x:d} · %{y:,.2f} hg/ha<extra></extra>"))
    fig.update_xaxes(type="linear", tickformat="d", separatethousands=False,
                     dtick=max(1, int((means.index.max()-means.index.min()) / 5)))
    fig.update_yaxes(title="hg/ha")
    chart(fig)


def top(data):
    st.subheader("Top five crops · mean hg/ha")
    bars(data.groupby("Item")[TARGET].mean().nlargest(5), "hg/ha")


def dashboard(data, audit, best, user, records):
    theme.home_banner(user["name"], data, audit)
    a, b, c = st.columns(3)
    a.metric("Best model", best.Model, border=True)
    b.metric("Test R²", f"{best.R2:.4f}", border=True)
    c.metric("Mean yield · hg/ha", f"{data[TARGET].mean():,.0f}", border=True)
    left, right = st.columns(2)
    with left:
        trend(data)
    with right:
        top(data)
    st.subheader("Recent predictions")
    if records:
        show_table(table(records[:5]))
    else:
        st.info("Your latest estimates will appear here after your first prediction.")


def performance(metrics):
    st.caption("Higher R² and lower errors are better. CV R² averages training folds. MAE and RMSE use hg/ha.")
    labels = {"R2":"Test R²", "CV R2":"CV R²", "MAE":"MAE (hg/ha)", "RMSE":"RMSE (hg/ha)"}
    show_table(metrics.rename(columns=labels))
    for row in [("R2", "CV R2"), ("MAE", "RMSE")]:
        for col, key in zip(st.columns(2), row):
            with col:
                st.subheader(labels[key])
                scores = metrics.set_index("Model")[key].dropna()
                if scores.empty:
                    st.caption("No validation scores recorded.")
                else:
                    bars(scores, labels[key], 4 if "R2" in key else 2)


def analysis(data):
    trend(data)
    a, b = st.columns(2)
    a.subheader("Harvests by crop")
    with a:
        bars(data.Item.value_counts(), "harvests", 0)
    b.subheader("Mean yield by crop (hg/ha)")
    with b:
        bars(data.groupby("Item")[TARGET].mean(), "hg/ha")
    for col, key, title in zip([a, b], [NUM[1], NUM[3]], ["Annual rainfall (mm)", "Temperature (°C)"]):
        with col:
            distribution(data[key], title)
    distribution(data[NUM[2]], "Pesticide usage (tonnes)")
    st.subheader("Correlations")
    frame = data[NUM + [TARGET]].copy()
    frame.columns = LABELS[2:] + ["Yield"]
    heat = go.Figure(go.Heatmap(z=frame.corr().values, x=list(frame), y=list(frame),
                               zmin=-1, zmax=1, colorscale=["#e9ab66","#0b2b20","#00d68f"],
                               texttemplate="%{z:.2f}", hovertemplate="%{x} · %{y} %{z:.3f}<extra></extra>"))
    chart(heat, 380)


def distribution(values, label):
    fig = go.Figure(go.Histogram(x=values, nbinsx=25, marker_color=GREEN))
    fig.update_layout(bargap=.06, xaxis_title=label, yaxis_title="Harvests")
    chart(fig)


def importance():
    st.write("Random Forest · share of impurity reduction (%)")
    weights = pd.Series(json.loads((REPORTS / "importance.json").read_text()))
    bars(weights.sort_values(ascending=False) * 100, "Importance (%)")
    st.caption("Area and crop each combine all their encoded categories. Importance does not establish causation.")



    descriptions = {
        "Area":"Regional differences captured by country indicators.",
        "Crop":"Typical yield differences between crop types.",
        "Year":"Variation across harvest years.",
        "Rainfall":"Variation with annual precipitation.",
        "Pesticides":"Variation with recorded pesticide usage in tonnes.",
        "Temperature":"Variation with average temperature in °C."}
    for key, value in weights.sort_values(ascending=False).items():
        st.write(f"**{key} · {value:.2%}** — {descriptions[key]}")


def smart(data):
    top(data)
    crop = st.selectbox("Explore a crop", sorted(data.Item.unique()))
    subset = data[data.Item == crop]
    st.subheader("Highest regional averages")
    regions = subset.groupby("Area")[TARGET].agg(["mean", "size"]).nlargest(5, "mean")
    show_table(regions.rename(columns={"mean":"Mean hg/ha", "size":"Harvests"}), hide_index=False)
    trend(subset)
    for col, key, title in zip(st.columns(2), [NUM[1], NUM[3]], ["Rainfall (mm)", "Temperature (°C)"]):
        correlation = subset[key].corr(subset[TARGET])
        col.subheader(title)
        col.caption(f"Pearson correlation with yield · {correlation:.3f}" if pd.notna(correlation) else "Insufficient variation")
        col.scatter_chart(subset.rename(columns={key:title, TARGET:"hg/ha"}), x=title, y="hg/ha", color=GREEN)
    st.info("Historical associations cannot establish cause or guarantee future yields or profit.")



def about(data, audit, metrics):
    st.subheader("Crop Yield Prediction Using Machine Learning")
    st.write("How much crop might one hectare produce under a given set of conditions? "
             "Yield Explorer estimates yield from area, crop, year, rainfall, pesticide usage and temperature.")
    st.subheader("Dataset")
    st.write(f"crop_yield.csv contains {audit['records']:,} records from {int(data.Year.min())}–{int(data.Year.max())}. "
             f"After cleaning, {len(data):,} harvests cover {data.Area.nunique()} regions and {data.Item.nunique()} crops. "
             "One tonne per hectare equals 10,000 hg/ha.")
    st.subheader("Workflow")
    st.write("Remove incomplete and duplicate records, then average readings for each area, crop and year. "
             "Reserve 20% of harvests for testing. Encode area and crop and standardize numeric inputs within each training fold. "
             "Compare five-fold validation results and select the pipeline with the highest test R².")
    st.subheader("Models")
    st.write(" · ".join(metrics.Model))
    st.write(f"Selected model **{metrics.iloc[0].Model}** · Test R² **{metrics.iloc[0].R2:.4f}**")
    st.subheader("Limitations")
    st.write("The random split measures historical performance. Selecting the winner on the test set can make its score optimistic. "
             "Future weather, soil and management may differ. Slider changes show model sensitivity and cannot establish cause or guarantee profit.")
