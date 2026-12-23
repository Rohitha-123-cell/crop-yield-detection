import unittest
from streamlit.testing.v1 import AppTest
from src.predict import load_model, predict
from src.preprocessing import dataset, FEATURES


class ProjectTests(unittest.TestCase):
    def test_prediction(self):
        model = load_model()
        row = dataset()[0][FEATURES].iloc[0].tolist()
        raw, tonnes = predict(model, *row)
        self.assertGreater(raw, 0)
        self.assertAlmostEqual(raw, tonnes * 10000)
        for i, bad in enumerate(["", "", 0, -1, -1, float("nan")]):
            invalid = row.copy()
            invalid[i] = bad
            with self.assertRaises(ValueError):
                predict(model, *invalid)


    def test_pages(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        from src import database as db, authentication as auth, reports
        with tempfile.TemporaryDirectory() as tmp, patch.object(db, "DB", Path(tmp)/"test.db"):
            app = AppTest.from_file("app.py", default_timeout=90).run()

            def check():
                self.assertFalse(app.exception or app.error, [v.value for v in list(app.exception)+list(app.error)])

            def click(label):
                next(b for b in app.button if b.label == label).click().run()

            def fill(*values):
                for widget, value in zip(app.text_input, values):
                    widget.set_value(value)

            check()
            self.assertFalse(app.radio)
            click("Forgot password?")
            click("Back to login")
            click("Create account")
            password = "ExamplePassword123"
            email = "review@example.com"
            fields = ("Test Account", email, "1234567890", password, password)
            fill(*fields)
            click("Create account")
            check()
            token = app.code[0].value
            click("Create account")
            fill(*fields)
            click("Create account")
            self.assertTrue(app.error)
            click("Back to login")
            fill(email, "wrong")
            click("Login")
            self.assertTrue(app.error)
            self.assertFalse(app.radio)
            fill(email, password)
            app.checkbox[0].check()
            click("Login")
            check()
            self.assertEqual(app.session_state.duration, 43200)
            self.assertEqual(len(app.radio[0].options), 14)
            for page in app.radio[0].options:
                app.radio[0].set_value(page).run()
                check()
                self.assertEqual(app.session_state.uid, 1)
                if page == "Ask AI":
                    click("How accurate is the model?")
                    check()
                    self.assertIn("Random Forest", app.session_state.conversation[-1][1])
                    app.chat_input[0].set_value("Compare maize and wheat in India").run()
                    check()
                    self.assertIn("Wheat", app.session_state.conversation[-1][1])
                    app.chat_input[0].set_value("What about 2012?").run()
                    check()
                    self.assertIn("India", app.session_state.conversation[-1][1])
                    click("Clear chat")
                    self.assertFalse(app.session_state.conversation)
                    with patch("requests.Session.get", side_effect=__import__("requests").ConnectionError):
                        app.toggle[0].set_value(True).run()
                        check()
                        self.assertTrue(app.info)
                    app.chat_input[0].set_value("Predict wheat in India").run()
                    check()
                    self.assertIn("Model estimate", app.session_state.conversation[-1][1])
                    self.assertFalse(db.history(1))
                if page == "Crop Yield Prediction":
                    click("Predict Crop Yield")
                    check()
                    self.assertEqual(len(app.metric), 2)
                    self.assertTrue(any("Tree spread" in m.value for m in app.markdown))
                    self.assertGreaterEqual(len(app.get("plotly_chart")), 2)
                    self.assertEqual(len(app.dataframe[0].value), 5)
                    records = db.history(1)
                    self.assertEqual(len(records), 1)
                    row = records[0]
                    from src.assistant import answer
                    explanation, _ = answer("Explain my latest prediction", dataset()[0], None, records, {})
                    self.assertIn("SHAP contributions", explanation)
                    self.assertTrue(reports.pdf(db.profile(1), row).startswith(b"%PDF"))
                    self.assertIn(row["crop"], reports.table(records).to_csv(index=False))
                    self.assertEqual(len(app.slider), 3)
                    self.assertEqual(len(app.get("download_button")), 1)
                    app.slider[0].set_value(row["rain"] + 1.).run()
                    check()
                    self.assertEqual(db.history(1), records)
                    self.assertTrue(any("Preview" in m.value for m in app.markdown))
                    year = next(w for w in app.number_input if w.label == "Harvest year")
                    year.set_value(int(dataset()[0].Year.max()) + 1).run()
                    check()
                    self.assertTrue(any("training range" in w.value for w in app.warning))
                    self.assertFalse(app.slider)
                    auth.register("Other User", "other@example.com", fields[2], password, password)
                    db.delete(2, row["id"])
                    self.assertFalse(db.history(2))
                    self.assertEqual(db.history(1), records)
                if page == "Prediction History":
                    self.assertEqual(len(app.get("download_button")), 2)
                    app.selectbox[0].select(row["crop"])
                    app.selectbox[1].select(row["year"])
                    fill("unmatched")
                    app.run()
                    self.assertFalse(app.dataframe)
                    fill(row["country"])
                    app.run()
                    check()
                    self.assertTrue(app.dataframe)
                    app.checkbox[0].check().run()
                    click("Delete prediction")
                    check()
                    self.assertFalse(db.history(1))
                if page == "Crop Comparison":
                    click("Compare crops")
                    check()
                    frame = app.dataframe[0].value
                    self.assertGreaterEqual(len(frame), 2)
                    self.assertEqual(len(db.history(1)), len(frame))
                    self.assertAlmostEqual(frame.loc[row["crop"], "hg/ha"], row["yield_hg"])
                if page == "Crop Ranking":
                    before = db.history(1)
                    click("Rank crops")
                    check()
                    self.assertEqual(before, db.history(1))
                    country = app.selectbox[0].value
                    data = dataset()[0]
                    self.assertEqual(set(app.dataframe[0].value.Crop), set(data[data.Area == country].Item))
                if page == "World Yield Map":
                    self.assertTrue(app.dataframe)
                if page == "Bulk Prediction":
                    self.assertTrue(app.get("file_uploader"))
                if page == "Model Performance":
                    self.assertEqual(len(app.get("plotly_chart")), 4)
                if page == "User Profile":
                    fill("Edited Name", email, fields[2], password)
                    click("Save changes")
                    check()
                    self.assertEqual(db.profile(1)["name"], "Edited Name")
            click("Logout")
            self.assertNotIn("conversation", app.session_state)
            check()
            self.assertFalse(app.radio)
            click("Forgot password?")
            fill(email, token, password+"2", password+"2")
            click("Reset password")
            check()
            with self.assertRaises(ValueError):
                auth.reset(email, token, password, password)
            self.assertEqual(auth.login(email, password+"2")[0], 1)


    def test_batch_and_explanations(self):
        import numpy as np
        from src.bulk import batch
        from src.explain import contributions, nearest
        from src.preprocessing import MODEL
        data, _ = dataset()
        model = load_model()
        sample = data[FEATURES].iloc[:6].copy()
        content = sample.to_csv(index=False).encode()
        results = batch(content, model, data)
        np.testing.assert_allclose(results["Yield (hg/ha)"], model.predict(sample))
        for values in sample.iloc[[0, -1]].itertuples(index=False, name=None):
            base, effects = contributions(model, MODEL.stat().st_mtime_ns, values)
            self.assertAlmostEqual(base + effects.sum(), predict(model, *values)[0], places=2)
        invalid = [b"", b"Area,Item", content+b"junk", b"\xff", content.splitlines()[0]]
        for name, value in zip(FEATURES, ["Unknown", "Unknown", 2020.2, -1, -1, float("inf")]):
            invalid.append(sample.assign(**{name:value}).to_csv(index=False).encode())
        for payload in invalid:
            with self.assertRaises(ValueError):
                batch(payload, model, data)
        area, crop, year, rain, pest, temp = sample.iloc[-1]
        matches = nearest(data, dict(country=area, crop=crop, year=year, rain=rain, pesticides=pest, temp=temp))
        self.assertEqual(len(matches), 5)
        self.assertTrue((matches.Year < year).all() and (matches.Item == crop).all())
        self.assertTrue(matches.Distance.is_monotonic_increasing)


    def test_assistant(self):
        import pandas as pd
        from src.assistant import answer, local_chat
        from src.preprocessing import ROOT
        from unittest.mock import patch
        data, _ = dataset()
        metrics = pd.read_csv(ROOT / "reports/metrics.csv")
        def ask(q, records=None):
            return answer(q, data, metrics, records or [], {})[0]
        self.assertIn("no saved", ask("Explain my latest prediction"))
        self.assertIn("SHAP", ask("What is SHAP?"))
        self.assertIn("No matching", ask("Wheat in India in 2099"))
        self.assertIn("Rice, paddy", ask("Rice in India"))
        self.assertIsNone(ask("How does photosynthesis work?"))
        with patch("requests.Session.post") as post:
            post.return_value.json.return_value = {"message":{"content":"Local reply"}}
            self.assertEqual(local_chat("test", [{"role":"user","content":"Hello"}]), "Local reply")
