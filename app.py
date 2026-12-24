
"""Yield Explorer • start with streamlit run app.py."""
import sqlite3
import pandas as pd
import streamlit as st
from src import accounts, database as db, insights, reports, scenarios
from src.preprocessing import CSV, MODEL, ROOT, dataset

from src.ui import theme
from src.world import world
from src.bulk import bulk
from src.assistant import assistant

st.set_page_config(page_title="Yield Explorer", page_icon=":material/eco:", layout="wide")
theme.apply()


@st.cache_data
def read_data(version):
    return dataset()


def main():
    db.initialize()
    user = accounts.gate()

    if user is None:
        st.stop()

    data, audit = read_data(CSV.stat().st_mtime_ns if CSV.exists() else None)

    if not MODEL.exists():
        raise ValueError("Missing models/best.joblib. Restore the trained pipeline.")

    if CSV.stat().st_mtime_ns > MODEL.stat().st_mtime_ns:
        st.warning("The dataset file is newer than the model. Check that they match.")

    metrics = pd.read_csv(ROOT / "reports/metrics.csv").sort_values("R2", ascending=False)
    best = metrics.iloc[0]
    records = db.history(user["id"])

    pages = {
        "Home Dashboard": ("dashboard", lambda: insights.dashboard(data, audit, best, user, records)),
        "Ask AI": ("forum", lambda: assistant(data, metrics, records)),
        "Crop Yield Prediction": ("grass", lambda: scenarios.scenario(data, user, best.Model)),
        "Bulk Prediction": ("upload_file", lambda: bulk(data)),
        "Prediction History": ("history", lambda: reports.history(user, records)),
        "Crop Comparison": ("compare_arrows", lambda: scenarios.scenario(data, user, best.Model, True)),
        "Crop Ranking": ("leaderboard", lambda: scenarios.scenario(data, user, best.Model, ranking=True)),
        "Model Performance": ("speed", lambda: insights.performance(metrics)),
        "World Yield Map": ("public", lambda: world(data)),
        "Data Analysis": ("analytics", lambda: insights.analysis(data)),
        "Feature Importance": ("bar_chart", insights.importance),
        "Smart Crop Insights": ("lightbulb", lambda: insights.smart(data)),
        "About Project": ("school", lambda: insights.about(data, audit, metrics)),
        "User Profile": ("person", lambda: accounts.profile(user, len(records))),
    }

    page = theme.navigation(user, pages, accounts.switch, data)
    icon, render = pages[page]
    theme.header(page, icon)
    render()


try:
    main()
except sqlite3.IntegrityError:
    st.error("That email address is already registered.")
except sqlite3.Error:
    st.error("Cannot access the local database. Check folder permissions and try again.")
except (OSError, ValueError, KeyError, IndexError) as error:
    st.error(str(error))
