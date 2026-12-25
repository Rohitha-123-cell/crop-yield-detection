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
    st.caption(f"FAOSTAT national yields · {data.iso3.eq('IND').sum():,} Indian records · NASA POWER point climate")
    a, b, c = st.columns(3)
    a.metric("Default model", "Random Forest", border=True)
    b.metric("Later years · R²", f"{best['R2']:.4f}", border=True)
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
    expanded = json.loads((REPORTS / "verified.json").read_text())
    st.subheader("Verified Random Forest · chronological test")
    st.write(f"Trained before {expanded['cutoff']} · {expanded['test']:,} later harvests · "
             f"R² {expanded['R2']:.4f} · MAE {expanded['MAE']:,.2f} hg/ha · RMSE {expanded['RMSE']:,.2f} hg/ha")
    paired = expanded["paired"]
    st.caption(f"On {paired['n']:,} harvests with prior-year observations, model MAE was "
               f"{paired['model']['MAE']:,.2f} vs previous-year MAE {paired['previous_year']['MAE']:,.2f} hg/ha.")
    st.caption("Previous-year yield uses the recorded value from exactly one year earlier, including prior test years. "
               "India has no observations in this test period.")
    show_table(pd.DataFrame([{"Method":name, "R²":paired[key]["R2"], "MAE (hg/ha)":paired[key]["MAE"],
                              "RMSE (hg/ha)":paired[key]["RMSE"]}
                             for name,key in [("Random Forest","model"),("Previous year","previous_year")]]))
    st.subheader("Original models · random split")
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
    a.subheader("Most recorded crops · top 15")
    with a:
        bars(data.Item.value_counts().head(15), "harvests", 0)
    b.subheader("Highest mean yield · top 15")
    with b:
        bars(data.groupby("Item")[TARGET].mean().nlargest(15), "hg/ha")
    with st.expander("All crop averages and counts"):
        show_table(data.groupby("Item")[TARGET].agg(["mean","size"]).rename(columns={"mean":"Mean hg/ha","size":"Harvests"}), False)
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
    st.write("Verified Random Forest · share of impurity reduction (%)")
    weights = pd.Series(json.loads((REPORTS / "verified.json").read_text())["importance"])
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
    st.write(f"harvests.csv contains {audit['records']:,} records from {int(data.Year.min())}–{int(data.Year.max())}. "
             f"After cleaning, {len(data):,} harvests cover {data.Area.nunique()} regions and {data.Item.nunique()} crops. "
             "One tonne per hectare equals 10,000 hg/ha.")
    st.write("FAOSTAT QCL provides national yield in kg/ha, converted to hg/ha. "
             "FAOSTAT pesticide totals are in tonnes. NASA POWER provides rainfall and temperature "
             "at one World Bank reference point per country, usually the capital. "
             "These are local climate proxies, which can differ substantially from growing regions.")
    st.write(f"India · {data.iso3.eq('IND').sum():,} observations through {data.loc[data.iso3.eq('IND'), 'Year'].max()}. State and district coverage is unavailable.")
    st.subheader("Workflow")
    st.write("Match by country and calendar year. Require complete monthly climate series and unique crop observations. "
             "Fit the encoder, scaler and Random Forest on earlier years. Evaluate on the final three years.")
    result = json.loads((REPORTS/"verified.json").read_bytes())
    st.write(f"Default Random Forest · held-out R² {result['R2']:.4f}")
    st.caption("Original models remain available for historical comparison on a different dataset and split.")
    st.subheader("Limitations")
    st.write("Annual weather and pesticide totals may be known only after harvest. Estimates are simulations. "
             "Soil, crop location, management, price and profit are outside this model.")
