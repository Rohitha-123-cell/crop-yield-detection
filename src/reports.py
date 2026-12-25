"""Prediction history, exports and individual reports."""
from io import BytesIO
from datetime import date
import pandas as pd
import streamlit as st
from . import database as db

COLUMNS = {"crop":"Crop", "country":"Country", "year":"Year", "rain":"Rainfall (mm)",
           "pesticides":"Pesticides (t)", "temp":"Temperature (°C)", "yield_hg":"Yield (hg/ha)",
           "created":"Date (UTC)", "model":"Model"}


def table(records):
    return pd.DataFrame(records)[list(COLUMNS)].rename(columns=COLUMNS)


def show_table(frame, hide_index=True):
    config = {"Crop": st.column_config.TextColumn(width=210),
              "_index": st.column_config.TextColumn(width=200),
              "Year": st.column_config.NumberColumn(format="%d")}
    for col in frame.select_dtypes("float"):
        digits = 4 if col in ("Test R²", "CV R²", "Tonnes/ha") else 2
        config[col] = st.column_config.NumberColumn(format=f"%.{digits}f")
    st.dataframe(frame, hide_index=hide_index, column_config=config)


def pdf(user, row):
    from matplotlib.figure import Figure
    fig = Figure(figsize=(8.27, 11.69))
    fig.text(.09, .91, "YIELD EXPLORER", size=23, weight="bold", color="#155439")
    fig.text(.09, .86, f"Crop yield estimate  /  #{row['id']}", size=16)
    lines = [("Name", user["name"]), ("Email", user["email"]), ("Phone", user["phone"])]
    lines += [(label, f"{row[key]:,.2f}" if isinstance(row[key], float) else str(row[key])) for key, label in COLUMNS.items()]
    lines.append(("Tonnes/hectare", f"{row['yield_hg']/10000:,.4f}"))
    for i, (label, value) in enumerate(lines):
        y = .79 - i*.052
        fig.text(.09, y, label, color="#27704e")
        fig.text(.38, y, value, parse_math=False, fontsize=min(11, 320/len(value)))
    fig.text(.09, .07, "Model estimates may differ from actual harvests.", color="#54685f")
    output = BytesIO()
    fig.savefig(output, format="pdf", bbox_inches="tight", pad_inches=.45)
    return output.getvalue()


def download(user, row):
    st.download_button("Download PDF", lambda: pdf(user, row), f"yield-{row['id']}.pdf",
                       "application/pdf", on_click="ignore", icon=":material/picture_as_pdf:")


def filtered(records, crop, year, search):
    return [r for r in records if (not crop or r["crop"] == crop)
            and (not year or r["year"] == year)
            and search.strip().casefold() in " ".join(str(r[k]) for k in COLUMNS).casefold()]


def history(user, records):
    st.caption(f"{len(records)} predictions saved")
    if not records:
        st.info("Run a prediction to start your history.")
        return
    a, b, c = st.columns(3)
    crop = a.selectbox("Crop", sorted({r["crop"] for r in records}), index=None, placeholder="All crops")
    year = b.selectbox("Year", sorted({r["year"] for r in records}), index=None, placeholder="All years")
    rows = filtered(records, crop, year, c.text_input("Search history"))
    dates = st.date_input("Prediction dates (UTC)", value=(), format="YYYY-MM-DD")
    if len(dates) == 2:
        rows = [r for r in rows if dates[0] <= date.fromisoformat(r["created"][:10]) <= dates[1]]
    if not rows:
        st.info("No matches. Try clearing a filter.")
        return
    frame = table(rows)
    show_table(frame)
    st.download_button("Download CSV", frame.to_csv(index=False).encode("utf-8-sig"),
                       "history.csv", "text/csv", on_click="ignore")
    options = {r["id"]:r for r in rows}
    def label(key):
        r = options[key]
        return f"#{key} · {r['crop']} · {r['country']} · {r['created']} UTC"
    key = st.selectbox("Individual report", list(options), format_func=label)
    download(user, options[key])
    if st.checkbox(f"Confirm permanent deletion of prediction #{key}", key=f"delete-{key}"):
        if st.button("Delete prediction"):
            db.delete(user["id"], key)
            st.rerun()
