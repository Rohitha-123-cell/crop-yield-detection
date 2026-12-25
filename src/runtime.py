"""Share read-only public harvest data across interactions and sessions."""
import streamlit as st
from .preprocessing import ROOT, EXPANDED, expanded_data


@st.cache_resource(max_entries=1, show_spinner="Loading validated harvests…")
def _read(csv_version, report_version):
    return expanded_data()


def harvests():
    return _read(EXPANDED.stat().st_mtime_ns, (ROOT/"reports/validation.json").stat().st_mtime_ns)
