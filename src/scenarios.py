"""Shared controls for individual and comparative estimates."""
import streamlit as st
import pandas as pd
from .preprocessing import MODEL, NUM, LABELS, TARGET, split_data, EXTRA_MODEL, EXTRA_NAME, CSV, dataset
from .insights import bars
from .ui import theme
from .predict import predict, load_model, predict_crops
from . import database as db, reports, explain

@st.cache_resource(max_entries=1)
def read_model(version, path=MODEL):
    model = load_model(path)
    if hasattr(model[-1], "n_jobs"):
        model[-1].n_jobs = 1
    return model


@st.cache_data
def original_data(version):
    return dataset()[0]


def choose_model(data):
    expanded = st.toggle("Use verified crop model", value=True, help="Turn off to use the original project model.")
    path = EXTRA_MODEL if expanded else MODEL
    model = read_model(path.stat().st_mtime_ns, path)
    if expanded:
        st.caption("FAOSTAT · NASA POWER climate at one reference point per country. Pesticides are national totals.")
    else:
        data = original_data(CSV.stat().st_mtime_ns)
    return data, model, expanded



@st.cache_data
def training_ranges(data):
    train, _, _ = split_data(data)
    return train[NUM].agg(["min", "max"])


def warnings(bounds, values, local, items):
    units = ["", " mm", " t", " °C"]
    for key, label, value, unit in zip(NUM, LABELS[2:], values, units):
        low, high = bounds[key]
        if not low <= value <= high:
            limits = f"{int(low)}–{int(high)}" if key == "Year" else f"{low:,.2f}–{high:,.2f}"
            st.warning(f"{label} {value:g}{unit} is outside the training range of {limits}{unit}. "
                       "This estimate may be unreliable.")
    for crop in items:
        history = local[local.Item == crop]
        outside = [label for key, label, v in zip(NUM, LABELS[2:], values)
                   if not history[key].min() <= v <= history[key].max()]
        if outside:
            st.caption(f"{crop} · Outside local historical range — " + ", ".join(outside))


def result(user, row, history, model, bounds):
    raw = row["yield_hg"]
    mean = history[TARGET].mean()
    crop, area = row["crop"], row["country"]
    with st.container(key="result", border=True):
        st.subheader(f"{crop} · {area} · {row['year']}")
        st.caption(f"Saved {row['created']} UTC · {row['model']}")
        theme.gauge(raw, history[TARGET].max(), bounds, row)
        a, b = st.columns(2)
        a.metric("Predicted yield (hg/ha)", f"{raw:,.2f}", delta=f"{raw-mean:+,.2f} vs average")
        b.metric("Tonnes/ha", f"{raw/10000:,.4f}", delta=f"{(raw-mean)/10000:+,.4f} vs average")
        st.write(f"Historical average across {len(history)} harvests · **{mean:,.2f} hg/ha** "
                 f"({mean/10000:,.4f} tonnes/ha)")
        explain.tree_range(model, row)
        reports.download(user, row)

    with st.expander("Why this prediction? · SHAP"):
        explain.why(model, row)

    st.subheader("Climate Simulator")
    st.write("Model simulation only. This is not a weather or harvest forecast.")
    st.caption("Adjust the saved inputs to preview a new estimate. History and the PDF keep the original values.")
    values = [row["year"]]
    for col, key, field, label in zip(st.columns(3), NUM[1:], ["rain", "pesticides", "temp"],
                                    ["Rainfall (mm)", "Pesticides (tonnes)", "Temperature (°C)"]):
        start = float(row[field])
        low, high = bounds[key]
        values.append(col.slider(label, min(float(low), start), max(float(high), start),
                                 start, step=0.01, key=f"preview-{row['id']}-{key}"))
    preview, tonnes = predict(model, area, crop, *values)
    st.write(f"**Preview · {preview:,.2f} hg/ha** ({tonnes:,.4f} tonnes/ha) · "
             f"{preview-raw:+,.2f} hg/ha from the saved estimate")
    bars(pd.Series({"Saved estimate": raw, "Simulation": preview}), "hg/ha")
    if values[1:] != [row["rain"], row["pesticides"], row["temp"]]:
        warnings(bounds, values, history, [crop])


def scenario(data, user, name, compare=False, ranking=False):
    data, model, expanded = choose_model(data)
    if expanded:
        name = EXTRA_NAME
    bounds = model.training_bounds if expanded else training_ranges(data)
    areas, crops = model[0].named_transformers_["category"].categories_
    available = data[data.Item.isin(crops) & data.Area.isin(areas)]
    counts = available.groupby("Area").Item.nunique()
    with st.container(key="inputs", border=True, gap="small"):
        a, b = st.columns(2)
        area = a.selectbox("Country / Area", counts[counts >= (2 if compare else 1)].index)
        local = available[available.Area == area]
        options = sorted(local.Item.unique())
        if ranking:
            items = options
            b.write(f"**{len(items)} recorded crops** · Same conditions for each")
        elif compare:
            items = b.multiselect("Crop types", options, default=options[:2])
            if len(items) < 2:
                st.info("Select at least two crops.")
                return
        else:
            items = [b.selectbox("Crop type", options)]
        if expanded:
            st.caption(f"{area} · last available year {local.Year.max()} · climate reference "
                       f"{local.latitude.iloc[0]:.3f}°, {local.longitude.iloc[0]:.3f}° (latitude, longitude)")
        history = local[local.Item == items[0]]
        latest = history.sort_values("Year").iloc[-1]
        st.caption(f"Defaults from {items[0]} in {int(latest.Year)} · Training years "
                   f"{int(bounds.Year['min'])}–{int(bounds.Year['max'])}")
        left, right = st.columns(2)
        prefix = f"{expanded}-{ranking}-{compare}-{area}-{items[0]}"
        year = left.number_input("Harvest year", 1, 9999, int(latest.Year), format="%d", key=prefix+"year")
        rain = right.number_input("Annual rainfall (mm)", min_value=0., value=float(latest[NUM[1]]), key=prefix+"rain")
        pesticides = left.number_input("Pesticide usage (tonnes)", min_value=0., value=float(latest[NUM[2]]), key=prefix+"pest")
        temp = right.number_input("Average temperature (°C)", -100., 100., float(latest.avg_temp), key=prefix+"temp")
        submit = st.button("Rank crops" if ranking else "Compare crops" if compare else "Predict Crop Yield", type="primary", width="stretch")

    values = [year, rain, pesticides, temp]
    warnings(bounds, values, local, items)
    if ranking:
        st.info("Ranking compares yield only. It ignores soil, price and profit. No estimates are saved.")
        if submit:
            with st.spinner("Ranking recorded crops…"):
                estimates = predict_crops(model, area, items, values)
            series = pd.Series(estimates, name="hg/ha").sort_values(ascending=False)
            bars(series.head(15), "hg/ha")
            reports.show_table(pd.DataFrame({"Rank": series.rank(ascending=False, method="min").astype(int),
                                             "Crop": series.index, "hg/ha": series, "Tonnes/ha": series/10000}))
        return
    uid = user["id"]
    signature = (uid, name, area, items, values, compare)
    if submit:
        scanning = st.empty()
        scanning.html('<div class="scan">Scanning growing conditions…</div>')
        with st.spinner("Estimating yield…"):
            results = predict_crops(model, area, items, values)
        scanning.empty()
        keys = db.save(uid, area, values, results, name)
        st.session_state.last_prediction = (signature, keys)
    previous, keys = st.session_state.get("last_prediction", (None, []))
    if previous != signature:
        return
    rows = [r for r in db.history(uid) if r["id"] in keys]
    if len(rows) != len(keys):
        return
    st.caption(f"{area} · {year} · {rain:,.2f} mm rainfall · {pesticides:,.2f} t pesticides · {temp:.2f} °C")
    if compare:
        st.success(f"Saved {len(keys)} estimates to Prediction History.")
        series = pd.Series({r["crop"]: r["yield_hg"] for r in rows}).sort_values(ascending=False)
        st.subheader(f"Highest estimate · {series.index[0]} · {series.iloc[0]:,.2f} hg/ha")
        reports.show_table(pd.DataFrame({"hg/ha": series, "Tonnes/ha": series/10000,
                                        "Gap from highest (hg/ha)": series.max()-series}), hide_index=False)
        bars(series, "hg/ha")
    else:
        result(user, rows[0], history, model, bounds)
        explain.similar(data, rows[0])
    st.caption("Actual harvests may differ from model estimates.")
