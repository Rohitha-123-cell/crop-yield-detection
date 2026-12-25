"""Validate a complete CSV before passing it to the saved pipeline."""
import csv
from io import StringIO
import numpy as np
import pandas as pd
import streamlit as st
from .preprocessing import FEATURES, NUM, MODEL
from .reports import show_table
from .scenarios import choose_model, training_ranges


def batch(content, model, data):
    if len(content) > 5_000_000:
        raise ValueError("Choose a CSV under 5 MB.")
    try:
        reader = csv.reader(StringIO(content.decode("utf-8-sig")), strict=True)
        header = [x.strip() for x in next(reader, [])]
        if sorted(header) != sorted(FEATURES):
            raise ValueError("Use exactly these six columns — " + ", ".join(FEATURES))
        rows = []
        for line, fields in enumerate(reader, 2):
            if not fields:
                continue
            if len(fields) != len(header):
                raise ValueError(f"Record {line} has the wrong number of fields.")
            rows.append([x.strip() for x in fields])
            if len(rows) > 10000:
                raise ValueError("Split the CSV into batches of up to 10,000 rows.")
    except (csv.Error, UnicodeDecodeError) as exc:
        raise ValueError("Choose a valid UTF-8 comma-separated CSV.") from exc
    if not rows:
        raise ValueError("Include at least one data row.")
    frame = pd.DataFrame(rows, columns=header)[FEATURES]
    areas, crops = model[0].named_transformers_["category"].categories_
    pairs = set(zip(data.Area, data.Item))
    for i, (area, crop) in enumerate(zip(frame.Area, frame.Item), 1):
        if area not in areas or crop not in crops or (area, crop) not in pairs:
            raise ValueError(f"Data row {i} needs a recorded Area and Item combination.")
    for key in NUM:
        values = pd.to_numeric(frame[key], errors="coerce")
        valid = np.isfinite(values)
        if key == "Year":
            valid &= values.between(1, 9999) & (values % 1 == 0)
        elif key == "avg_temp":
            valid &= values.between(-100, 100)
        else:
            valid &= values >= 0
        if not valid.all():
            raise ValueError(f"Check {key} in data row {int((~valid).idxmax())+1}.")
        frame[key] = values.astype(int if key == "Year" else float)
    bounds = model.training_bounds if hasattr(model, "training_bounds") else training_ranges(data)
    outside = (frame[NUM] < bounds.loc["min"]) | (frame[NUM] > bounds.loc["max"])
    predictions = model.predict(frame)
    if not np.isfinite(predictions).all() or (predictions < 0).any():
        raise ValueError("Invalid model result. Check the uploaded values.")
    frame["Yield (hg/ha)"] = predictions
    frame["Tonnes/ha"] = predictions / 10000
    frame["Outside training range"] = outside.any(axis=1)
    return frame


def bulk(data):
    data, model, expanded = choose_model(data)
    st.write("Upload up to 10,000 rows (5 MB). Use the six template columns and recorded area–crop pairs.")
    st.caption("Rainfall in mm/year · Pesticides in tonnes · Temperature in °C. Results stay out of saved history.")
    st.download_button("Download example CSV", data[FEATURES].head(5).to_csv(index=False),
                       "yield-inputs.csv", "text/csv", on_click="ignore")
    upload = st.file_uploader("UTF-8 CSV", type=["csv"], max_upload_size=5)
    if upload is None:
        return
    with st.spinner("Checking rows and predicting yields…"):
        results = batch(upload.getvalue(), model, data)
    count = int(results["Outside training range"].sum())
    if count:
        st.warning(f"{count} rows exceed training limits. Check the flagged results.")
    st.success(f"{len(results):,} predictions ready.")
    show_table(results.rename(columns={"Item":"Crop", NUM[1]:"Rainfall (mm)", NUM[2]:"Pesticides (t)",
                                       NUM[3]:"Temperature (°C)"}))
    st.download_button("Download results", results.to_csv(index=False).encode("utf-8-sig"),
                       "yield-results.csv", "text/csv", on_click="ignore")
