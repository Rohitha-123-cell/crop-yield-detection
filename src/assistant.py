"""Persistent agriculture assistant with offline retrieval and optional local chat."""
import re
from uuid import uuid4
from . import database as db

import requests
import streamlit as st

from .preprocessing import TARGET, MODEL, EXTRA_MODEL, EXTRA_NAME, NUM
from .scenarios import read_model
from .predict import predict

HELP = {
    "How do I predict crop yield?": "Open Crop Yield Prediction. Select an area and crop, check the year, rainfall, pesticide usage and temperature, then press Predict Crop Yield. Your result goes into Prediction History.",
    "What is SHAP? Why this prediction?": "SHAP shows how each input moves a prediction away from the model baseline. Expand Why this prediction? under a result. Green raises the estimate and gold lowers it. These effects describe the model, not cause and effect.",
    "What does tree spread mean? confidence range uncertainty": "The range runs from the 10th to 90th percentile of individual Random Forest tree estimates. It measures disagreement between trees. Actual yields can fall outside it.",
    "How does the climate simulator work? change temperature rainfall": "Run a prediction and adjust its Climate Simulator sliders. The preview uses the same model without overwriting the saved result. It is a simulation, not a weather forecast.",
    "How do I compare crops or rank crops?": "Crop Ranking tests all crops recorded in one country using the same conditions. Crop Comparison lets you choose a smaller set. Yield alone ignores soil, price and profit.",
    "How do I upload a CSV for bulk prediction?": "Open Bulk Prediction and download the example CSV. Keep the six headers and use recorded country and crop pairs. Upload up to 10,000 rows or 5 MB and download the results.",
    "How do I download a PDF or export history?": "Open Prediction History. Download CSV exports the filtered rows. Choose an individual report and click Download PDF for one prediction.",
    "What are the units hg ha tonnes per hectare conversion?": "Divide hg/ha by 10,000 to get tonnes per hectare. To estimate total tonnes, multiply tonnes per hectare by the area in hectares.",
    "How does random forest work?": "Each decision tree learns splits from training examples. Random Forest averages the trees’ yield estimates. The saved pipeline also encodes country and crop and scales numerical inputs.",
    "How is the dataset cleaned? duplicates missing values": "Incomplete rows and exact duplicates are removed. Repeated observations for the same area, crop and year are averaged into one harvest. This keeps one harvest from appearing in both training and test sets.",
}

PROMPTS = ("Explain my latest prediction", "Which crop had the highest yield in India?",
           "Compare maize and wheat in India", "How accurate is the model?")
URL = "http://127.0.0.1:11434/api/"


@st.cache_resource
def index():
    from sklearn.feature_extraction.text import TfidfVectorizer
    vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
    return vectorizer, vectorizer.fit_transform(HELP.keys())


def matching_names(question, names):
    # Match long names first so sweet potatoes do not also select potatoes.
    found = []
    for name in sorted(names, key=len, reverse=True):
        pattern = r"\b" + re.escape(name.lower()) + r"\b"
        question, count = re.subn(pattern, " ", question)
        if count:
            found.append(name)
    return found


def category(question):
    q = question.lower()
    for name, pattern in [
        ("Climate", "rain|temperature|climate|weather"),
        ("Prediction", "predict|estimate|result|shap"),
        ("Crop selection", "suitab|region|grow|recommend"),
        ("Model", "score|accur|model|factor|forest|performance"),
        ("Historical yields", "yield|crop|compar|year|histor")]:
        if re.search(pattern, q):
            return name
    return "General"


def saved_model(row):
    path = EXTRA_MODEL if row["model"] == EXTRA_NAME else MODEL
    if row["model"] == "Random Forest · expanded":
        path = MODEL.with_name("expanded.joblib")
    return read_model(path.stat().st_mtime_ns, path), path.stat().st_mtime_ns


def farm_question(q, data, records, context):
    areas = matching_names(q, data.Area.unique())
    crops = matching_names(q, data.Item.unique())
    if "factor" in q and ("crop" in q or "yield" in q):
        return ("The model uses country, crop, year, annual rainfall, pesticide use and average temperature. "
                "Feature Importance shows the verified forest’s overall ranking. SHAP explains one result. "
                "Soil, irrigation and farm management are outside this dataset."), context
    if "temperature" in q and re.search("increas|higher|rise|warmer|rises", q):
        if not records:
            return "Temperature effects vary by crop and region. Save a prediction first so I can simulate a 1 °C increase.", context
        row = records[0]
        if (areas and row["country"] not in areas) or (crops and row["crop"] not in crops):
            return "Save a prediction for that area and crop first so I can hold the other inputs fixed.", context
        from .explain import inputs
        model, _ = saved_model(row)
        values = inputs(row)
        if values[-1] + 1 > 100:
            return "This record is already at the temperature input limit.", context
        before = predict(model, *values)[0]
        after = predict(model, *values[:-1], values[-1]+1)[0]
        return (f"Using your latest {row['crop']} result in {row['country']}, adding 1 °C to {values[-1]:.2f} °C "
                f"with other inputs fixed changes the current model estimate from {before:,.2f} to {after:,.2f} "
                f"hg/ha ({after-before:+,.2f}). This is a simulation, not a forecast."), context
    if "rainfall" in q and re.search("affect|effect|relationship|correlat|impact", q):
        subset = data
        if crops:
            subset = subset[subset.Item.isin(crops)]
        if areas:
            subset = subset[subset.Area.isin(areas)]
        if subset[NUM[1]].nunique() < 2 or subset[TARGET].nunique() < 2:
            return "The matching records lack enough rainfall or yield variation to measure a relationship.", context
        corr = subset[NUM[1]].corr(subset[TARGET])
        return (f"Across {len(subset):,} matching harvests, rainfall and yield have a Pearson correlation of "
                f"{corr:.3f}. Different crops and regions can mask local patterns. This cannot establish causation."), context
    if "suitable" in q or "better historical yield" in q or "recommend" in q:
        if not areas and "my region" in q:
            areas = context.get("areas", []) or ([records[0]["country"]] if records else [])
        if not areas and ("suitable" in q or "recommend" in q):
            return "Which country should I check? Ask “Which crop is suitable for India?” for a historical comparison.", context
        subset = data[data.Area.isin(areas)] if areas else data
        if crops:
            subset = subset[subset.Item.isin(crops)]
        means = subset.groupby("Item")[TARGET].agg(["mean", "size"]).nlargest(5,"mean")
        if means.empty:
            return "No matching harvests for this selection.", context
        result = [f"{item} — {r['mean']/10000:.3f} tonnes/ha ({int(r['size'])} harvests)" for item,r in means.iterrows()]
        return ("Highest historical means · " + (", ".join(areas) or "all regions") + "\n" +
                "\n".join(result) + "\nYield alone cannot establish suitability. Soil, water access, price and profit are not assessed."), {"areas":areas}
    return None


def answer(question, data, metrics, records, context):
    q = question.lower().strip().rstrip("?.!")
    farming = farm_question(q, data, records, context)
    if farming:
        return farming
    if q in ("hi", "hello", "hey", "help", "what can you do"):
        return "Ask about your latest prediction, a model score or a recorded harvest. Try “Wheat in India in 2009”, then “What about 2010?”", {}
    if re.search(r"\b(my|latest|last|recent)\b.*\b(predictions?|predicted yield|estimate|result|history)\b", q) and "download" not in q:
        if not records:
            return "You have no saved predictions yet. Start in Crop Yield Prediction.", {}
        row = records[0]
        area, crop, value = row["country"], row["crop"], row["yield_hg"]
        local = data[(data.Area == area) & (data.Item == crop)]
        text = (f"Your latest saved result was {crop} in {area} for {row['year']}. "
                f"{row['model']} estimated {value:,.2f} hg/ha ({value/10000:.4f} tonnes/ha).")
        if not local.empty:
            mean = local[TARGET].mean()
            text += f" The recorded average was {mean:,.2f} hg/ha, a difference of {value-mean:+,.2f} hg/ha."
        if "explain" in q or "why" in q:
            from .explain import contributions, inputs
            model, version = saved_model(row)
            base, effects = contributions(model, version, inputs(row))
            if abs(base + effects.sum() - value) < .01:
                from .preprocessing import LABELS
                top = sorted(zip(LABELS, effects), key=lambda pair: abs(pair[1]), reverse=True)[:2]
                text += "\n\nLargest SHAP contributions relative to the model baseline of " + f"{base:,.2f} hg/ha\n"
                text += "\n".join(f"{label}   {effect:+,.2f} hg/ha" for label, effect in top)
                text += "\nThese explain the model output, not cause and effect."
        return text, {"areas":[area], "crops":[crop]}
    if re.search(r"\b(accuracy|accurate|score|performance|mae|rmse|r2|r²|best model|algorithms)\b", q):
        lines = [f"{m.Model}   R² {m.R2:.4f} · MAE {m.MAE:,.2f} · RMSE {m.RMSE:,.2f}"
                 for m in metrics.itertuples()]
        import json
        result = json.loads((MODEL.parents[1]/"reports/verified.json").read_bytes())
        return (f"Verified Random Forest · chronological test R² {result['R2']:.4f}, "
                f"MAE {result['MAE']:,.2f} and RMSE {result['RMSE']:,.2f} hg/ha.\n\n"
                + "Original random 80/20 test results, with errors in hg/ha\n\n" + "\n".join(lines)
                + "\n\nR² measures explained variation. These scores do not establish future forecasting accuracy."), {}
    if re.search(r"\b(how many|list|available|which) (countries|regions|crops|years|harvests)\b", q) and not matching_names(q, data.Area.unique()):
        if "crop" in q:
            return f"{data.Item.nunique()} crops are recorded. " + ", ".join(sorted(data.Item.unique())), {}
        return (f"The cleaned data contains {len(data):,} harvests, {data.Area.nunique()} regions and "
                f"{data.Year.nunique()} recorded years from {data.Year.min()} to {data.Year.max()}."), {}

    q = re.sub(r"\b(rice|paddy)\b(?!, paddy)", "rice, paddy", q) if "rice, paddy" not in q else q
    q = re.sub(r"\bcorn\b", "maize", q)
    areas = matching_names(q, data.Area.unique())
    crops = matching_names(q, data.Item.unique())
    years = [int(y) for y in re.findall(r"\b\d{4}\b", q)]
    follow = bool(re.match(r"(and |what about|how about|same |there |in |for )", q))
    if follow:
        areas = areas or context.get("areas", [])
        crops = crops or context.get("crops", [])
        years = years or context.get("years", [])
    if areas or crops:
        if re.search(r"\b(how many|list|available|which) crops\b", q) and areas and "highest" not in q:
            items = data.loc[data.Area.isin(areas), "Item"].unique()
            return f"{len(items)} recorded crops in {', '.join(areas)}. " + ", ".join(sorted(items)), {"areas":areas}
        if re.search(r"\b(soil|profit|price|fertilizer|disease|planting|irrigation|advice|grow|weather)\b", q):
            return None, context
        if re.search(r"\b(in|from) [a-z]", q) and not areas:
            return "I couldn't match that country. Use the country name shown in Crop Yield Prediction.", context
        subset = data
        if areas:
            subset = subset[subset.Area.isin(areas)]
        if crops:
            subset = subset[subset.Item.isin(crops)]
        filters = dict(areas=areas, crops=crops, years=years)
        if re.search(r"\b(predict|estimate|simulate)\b", q):
            if len(areas) != 1 or len(crops) != 1 or subset.empty or len(years)>1:
                return "Give one recorded crop and country, for example “Predict maize in India”.", context
            if re.search(r"rain|pesticide|temperature|°|\bmm\b", q):
                return "Use Crop Yield Prediction to set custom weather and pesticide inputs.", filters
            eligible = subset[subset.Year <= years[0]] if years else subset
            if eligible.empty:
                return "No matching conditions at or before that year.", filters
            latest = eligible.sort_values("Year").iloc[-1]
            year = years[0] if years else int(latest.Year)
            inputs = (latest.average_rain_fall_mm_per_year, latest.pesticides_tonnes, latest.avg_temp)
            model = read_model(EXTRA_MODEL.stat().st_mtime_ns, EXTRA_MODEL)
            countries, items = model[0].named_transformers_["category"].categories_
            if areas[0] not in countries or crops[0] not in items:
                return "This crop or country was absent from training.", filters
            raw, tonnes = predict(model, areas[0], crops[0], year, *inputs)
            warning = " Year outside the training range." if not model.training_bounds.Year["min"] <= year <= model.training_bounds.Year["max"] else ""
            if year != latest.Year:
                warning += " Earlier conditions are held fixed for this simulation."
            return (f"{crops[0]} · {areas[0]} · {year}\nModel estimate {raw:,.2f} hg/ha ({tonnes:.4f} tonnes/ha). "
                    f"I used {latest.Year} observations of {inputs[0]:,.2f} mm rain, {inputs[1]:,.2f} tonnes of pesticides "
                    f"and {inputs[2]:.2f} °C. This preview is unsaved and is not a forecast.{warning}"), filters
        if years:
            subset = subset[subset.Year.isin(years)]
        if subset.empty:
            return "No matching recorded harvest. Try a different year or crop.", filters
        groups = ["Area", "Item"] + (["Year"] if years else [])
        means = subset.groupby(groups)[TARGET].mean().sort_values(ascending="lowest" in q)
        lines = [f"{' · '.join(map(str,key))} — {value/10000:.4f} tonnes/ha" for key,value in means.head(10).items()]
        period = ", ".join(map(str, years)) if years else f"{subset.Year.min()}–{subset.Year.max()}"
        return (f"Recorded mean yields · {period} · up to 10 matches\n\n" + "\n".join(lines)
                + "\n\nSource: cleaned harvest records. Yield does not determine profit."), filters

    vectorizer, matrix = index()
    scores = (matrix @ vectorizer.transform([q]).T).toarray().ravel()
    # Ignore generic matches such as "How does ... work?" without a topic.
    topic = re.search(r"\b(shap|tree|spread|confidence|uncertainty|climate|simulator|rainfall|temperature|"
                      r"prediction|predictions|predict|yield|crops?|csv|bulk|pdf|history|export|units|"
                      r"tonnes|hectare|hg|forest|dataset|duplicates|harvests?)\b", q)
    if topic and scores.max() >= .3:
        return list(HELP.values())[scores.argmax()], {}
    return None, context



def local_chat(model, messages):
    # Only contact a local model. Keep database records and credentials out of the request.
    system = ("You are an agriculture and machine learning tutor. Reply briefly and clearly. "
              "You cannot access project files or run predictions. Never invent project results, "
              "scores or measurements. Label uncertainty and avoid chemical dosage instructions.")
    with requests.Session() as client:
        client.trust_env = False
        response = client.post(URL + "chat", json={
            "model": model, "stream": False, "options": {"num_predict": 350},
            "messages": [{"role":"system","content":system}] + messages[-8:]},
            timeout=(2, 90), allow_redirects=False)
        response.raise_for_status()
        return response.json()["message"]["content"].strip()


def assistant(data, metrics, records):
    state = st.session_state
    if "thread" not in state:
        state.thread = uuid4().hex
    if "conversation" not in state:
        state.conversation = []
        state.filters = {}
    st.caption("Ask about recorded harvests, compare crops or preview a prediction. Every answer is saved to My History. Clear chat starts a new conversation.")
    with st.container(horizontal=True, vertical_alignment="center"):
        generated = st.toggle("Local AI chat", help="Optional. Requires Ollama running on this computer with a downloaded model.")
        if st.button("Clear chat", icon=":material/delete_sweep:"):
            state.thread = uuid4().hex
            state.conversation = []
            state.filters = {}
    model = None
    if generated:
        try:
            with requests.Session() as client:
                client.trust_env = False
                response = client.get(URL + "tags", timeout=2, allow_redirects=False)
                response.raise_for_status()
                names = [m["name"] for m in response.json()["models"] if "cloud" not in m["name"].lower()]
            if names:
                model = st.selectbox("Ollama model", names)
        except (requests.RequestException, KeyError, TypeError, ValueError):
            pass
        if not model:
            st.info("No local Ollama model found. Project questions still work offline.")
        else:
            st.caption("Open-ended questions go to your local model. Verify generated advice before acting.")
    if not state.conversation:
        st.subheader("What would you like to explore?")
        st.write("Try “Predict wheat in India” or ask a follow-up like “What about 2009?”")
    selected = None
    with st.container(horizontal=True):
        for prompt in PROMPTS:
            if st.button(prompt):
                selected = prompt
    question = st.chat_input("Ask about crops, predictions or model performance…", max_chars=600) or selected
    if question and question.strip():
        with st.spinner("Checking your question…"):
            try:
                reply, filters = answer(question, data, metrics, records, state.filters)
            except ValueError as error:
                reply, filters = str(error), state.filters
            source = "Project assistant · offline"
            if reply is None and model:
                source = "Ollama · generated response"
                messages = [{"role":"user", "content":q} for q, _, _ in state.conversation[-3:]]
                messages.append({"role":"user","content":question})
                try:
                    reply = local_chat(model, messages)
                except (requests.RequestException, KeyError, ValueError, AttributeError, TypeError):
                    reply = "The local model could not answer. Check Ollama or try a project question."
            if not reply:
                reply = ("I couldn't match that to the project data. Try “Compare maize and wheat in India”, "
                         "“How does SHAP work?” or enable Local AI chat for broader questions.")
            db.log_answer(state.uid, state.thread, question, reply, category(question), source)
            state.filters = filters
            state.conversation = (state.conversation + [(question, reply, source)])[-20:]
    for prompt, reply, source in state.conversation:
        with st.chat_message("user"):
            st.text(prompt)
        with st.chat_message("assistant", avatar=":material/eco:"):
            st.caption(source)
            st.text(reply)
