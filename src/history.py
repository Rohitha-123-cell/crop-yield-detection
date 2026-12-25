"""User-scoped persistent prediction and assistant history."""
from datetime import date
import pandas as pd
import streamlit as st
from . import database as db, reports


def filter_chats(rows, search="", category=None, dates=()):
    needle = search.strip().casefold()
    return [r for r in rows if (not category or category == r["category"])
            and needle in (r["question"] + " " + r["answer"]).casefold()
            and (len(dates) != 2 or dates[0] <= date.fromisoformat(r["created"][:10]) <= dates[1])]


def export_chats(rows):
    frame = pd.DataFrame(rows)[["created", "conversation", "category", "question", "answer", "source"]]
    # Prevent user-entered text from becoming spreadsheet formulas.
    def safe(text):
        return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text
    return frame.map(safe).to_csv(index=False).encode("utf-8-sig")


def reset_chat():
    for key in ("conversation", "filters", "thread"):
        st.session_state.pop(key, None)


def chat_history(uid):
    rows = db.chats(uid)
    if not rows:
        st.info("Ask a question in Ask AI to start your history.")
        return
    search = st.text_input("Search questions and answers")
    a, b = st.columns(2)
    category = a.selectbox("Question category", sorted({r["category"] for r in rows}),
                           index=None, placeholder="All categories")
    dates = b.date_input("Chat dates (UTC)", value=(), format="YYYY-MM-DD")
    matches = filter_chats(rows, search, category, dates)
    st.caption(f"{len(matches):,} matching questions · {len(rows):,} saved")
    if matches:
        st.download_button("Export chat CSV", export_chats(matches), "assistant-history.csv",
                           "text/csv", on_click="ignore", icon=":material/download:")
        threads = {r["conversation"]: r for r in reversed(matches)}
        selected = st.selectbox("Conversation", list(reversed(threads)),
                                format_func=lambda k: f"#{threads[k]['id']} · {threads[k]['created']} · {threads[k]['question'][:70]}")
        for row in reversed(matches):
            if row["conversation"] != selected:
                continue
            with st.container(border=True):
                st.caption(f"{row['created']} UTC · {row['category']} · {row['source']}")
                st.text(row["question"])
                st.text(row["answer"])
                entry = row["id"]
                if st.checkbox("Confirm deletion of this answer and question", key=f"confirm_chat_{entry}"):
                    if st.button("Delete entry", key=f"remove_chat_{entry}"):
                        db.delete_chat(uid, entry)
                        reset_chat()
                        st.rerun()
    else:
        st.info("No matching questions. Try clearing the filters.")
    if st.checkbox("Confirm clearing all my assistant conversations, including hidden rows"):
        if st.button("Clear assistant history"):
            db.delete_chat(uid)
            reset_chat()
            st.rerun()


def my_history(user, records):
    st.caption("Your saved activity · Only visible to your account")
    predictions, conversations = st.tabs(["Prediction History", "Assistant Chat History"])
    with predictions:
        reports.history(user, records)
        if records and st.checkbox("Confirm clearing all my predictions, including hidden rows"):
            if st.button("Clear prediction history"):
                db.clear_predictions(user["id"])
                st.session_state.pop("last_prediction", None)
                st.rerun()
    with conversations:
        chat_history(user["id"])
