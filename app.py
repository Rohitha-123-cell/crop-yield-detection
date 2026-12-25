"""Yield Explorer • start with streamlit run app.py."""
import streamlit as st
import sqlite3
from contextlib import nullcontext
from src import accounts, database as db, supa
from src.ui import theme

st.set_page_config(page_title="Yield Explorer", page_icon=":material/eco:", layout="wide")
theme.apply()


@st.cache_resource
def initialize_database(path):
    db.initialize()
    return path


@st.cache_data(max_entries=1)
def original_harvests(version):
    from src.preprocessing import dataset
    import json
    from src.preprocessing import ROOT
    data, _ = dataset()
    return data, json.loads((ROOT/"reports/audit.json").read_bytes())


@st.cache_data(max_entries=1)
def scores(path, version):
    import pandas as pd
    return pd.read_csv(path).sort_values("CV R2", ascending=False)


def main():
    if st.session_state.get("demo"):
        st.session_state.uid = 1
        user = db.profile(1)
        st.info("Demo mode · Your work disappears when you leave the demo.")
    else:
        if not supa.config():
            initialize_database("postgres" if db.postgres() else str(db.DB))
        user = accounts.gate()

    if not isinstance(user, dict) or not user.get("id"):
        st.warning("Your session has expired. Please log in again.")
        st.stop()

    from src import insights, reports, scenarios
    from src.preprocessing import CSV, MODEL, ROOT
    from src.history import my_history
    from src.world import world
    from src.bulk import bulk
    from src.assistant import assistant

    data, audit = original_harvests(CSV.stat().st_mtime_ns)
    if not MODEL.exists():
        raise ValueError("Missing models/best.joblib. Restore the trained pipeline.")

    path = ROOT / "reports/metrics.csv"
    metrics = scores(path, path.stat().st_mtime_ns)
    best = metrics.iloc[0]
    def records():
        return db.history(user["id"])

    pages = {
        "Home Dashboard": ("dashboard", lambda: insights.dashboard(data, audit, best, user, records())),
        "Ask AI": ("forum", lambda: assistant(data, metrics, records())),
        "Crop Yield Prediction": ("grass", lambda: scenarios.scenario(data, user, best.Model)),
        "Bulk Prediction": ("upload_file", lambda: bulk(data)),
        "My History": ("manage_history", lambda: my_history(user, records())),
        "Prediction History": ("history", lambda: reports.history(user, records())),
        "Crop Comparison": ("compare_arrows", lambda: scenarios.scenario(data, user, best.Model, True)),
        "Crop Ranking": ("leaderboard", lambda: scenarios.scenario(data, user, best.Model, ranking=True)),
        "Model Performance": ("speed", lambda: insights.performance(metrics)),
        "World Yield Map": ("public", lambda: world(data)),
        "Data Analysis": ("analytics", lambda: insights.analysis(data)),
        "Feature Importance": ("bar_chart", insights.importance),
        "Smart Crop Insights": ("lightbulb", lambda: insights.smart(data)),
        "About Project": ("school", lambda: insights.about(data, audit, metrics)),
        "User Profile": ("person", lambda: accounts.profile(user, len(records()))),
    }

    page = theme.navigation(user, pages, accounts.switch, data)
    icon, render = pages[page]
    theme.header(page, icon)
    render()


try:
    with db.demo_storage(st.session_state.demo) if st.session_state.get("demo") else nullcontext():
        main()
except sqlite3.IntegrityError:
    st.error("That email address is already registered.")
except db.StorageError:
    st.error("Account storage unavailable. Check the connection and Supabase setup, then retry.")
    if "cloud" in st.session_state:
        st.button("Sign out", on_click=accounts.switch, key="storage_logout")
    else:
        accounts.demo_button()
except sqlite3.Error:
    st.error("Cannot access the local database. Check folder permissions and try again.")
except (OSError, ValueError, KeyError, IndexError) as error:
    st.error(str(error))
