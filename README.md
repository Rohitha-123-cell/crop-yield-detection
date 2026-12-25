# Yield Explorer — Agriculture Smart Prediction System

How much crop might one hectare produce under a given set of conditions? This college project compares four regression methods, explores historical harvests and serves the original Random Forest in a Streamlit dashboard. The goal is to estimate yield per hectare and explain model behavior. Total production would also require cultivated area.

## Default data and model

Choose **Try demo** for a presentation without an account. Demo work is temporary. Sign in to save your history.

The app uses harvests_clean.csv and models/best.joblib. The original 28,242 rows yield 13,130 distinct harvests after cleaning. The model uses six inputs and an 80/20 random split. The larger dataset is archived for prior prediction explanations.

## Rebuild the compact dataset and model

Run these only when rebuilding, never in the Streamlit start command.

~~~powershell
.\venv\Scripts\python.exe -m src.prepare
.\venv\Scripts\python.exe -m src.train_model
~~~

The preparation script checks yield_df.csv against yield.csv, rainfall.csv, temp.csv and pesticides.csv before grouping by country, crop and year. The 13,130 clean harvests include 184 from India. The model is selected by five-fold training CV and evaluated on an 80/20 crop-stratified random split. The score describes historical interpolation, not future forecasting.

## Run on Windows

Open PowerShell in the project folder. The supplied venv already has the packages. For a fresh environment with Python 3.12, run these setup commands once.

~~~powershell
py -3.12 -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
~~~

Run these commands from the same folder. Both trained models are included.

~~~powershell
.\venv\Scripts\python.exe -m unittest -v
.\venv\Scripts\python.exe -m streamlit run app.py
~~~

Open the local address printed by Streamlit, usually http://localhost:8501. Stop the server with Ctrl+C. On macOS or Linux use python3.12 -m venv venv and replace the Windows executable path with venv/bin/python.

## Using the local application

Choose Create account, enter your name, email and phone, and choose a password of 12–128 characters including uppercase, lowercase and a digit. Save the private recovery code displayed on the login screen. Forgot password uses your email and that code. Resetting rotates the code and invalidates existing sessions on their next action. There is no email delivery service.

Login opens Home Dashboard. Remember me extends the inactivity limit from 30 minutes to 12 hours within the current Streamlit session. Expiry is checked on the next interaction. Refresh restores the session from a random per-tab credential when session storage is available. Logout revokes the credential. Closing the tab normally discards it. Use Logout on shared devices.

- src/accounts.py and src/authentication.py implement registration, sign-in, password recovery and profile edits. Profile edits require the current password.
- src/database.py creates yield.sqlite3 on first use. Users have unique normalized email addresses, salted PBKDF2-SHA256 passwords and hashed recovery codes. Predictions reference their owner. Account contact details and history are stored unencrypted. Keep the database private and back it up separately.
- src/scenarios.py runs the saved pipeline. Crop Comparison applies the same inputs to every selected crop. Defaults come from the first crop. Both prediction modes save one record per crop.
- src/reports.py filters history, exports the displayed rows to CSV and generates individual PDFs with current account details and saved results. Check the confirmation box before deleting a record. Dates use UTC.
- src/insights.py displays the training reports and historical charts. Smart Crop Insights lets you choose a crop to inspect regional averages, annual trends and climate correlations.

This is a local college demonstration. Before public deployment add HTTPS, login rate limiting, verified email ownership and managed storage. The automated tests use a temporary database.

## Legacy data and preparation

crop_yield.csv contains the seven named fields from the supplied yield_df.csv. Only its unnamed index was omitted. The original files yield_df.csv, yield.csv, pesticides.csv, rainfall.csv and temp.csv remain available for reference. The original training script reads crop_yield.csv. Analytics use harvests.csv.

| Column | Meaning |
|---|---|
| Area | Country or region |
| Item | Crop |
| Year | Harvest year |
| average_rain_fall_mm_per_year | Annual rainfall in mm |
| pesticides_tonnes | Pesticide use in tonnes |
| avg_temp | Average temperature in degrees Celsius |
| hg/ha_yield | Target in hectograms per hectare |

The supplied file covers 1990–2013, 101 areas and 10 crops. All 28,242 rows have complete inputs and targets. After removing 2,310 exact duplicates, multiple temperature readings still share one yield per area, crop and year. Averaging environmental readings within each such group gives 13,130 harvests and keeps repeated labels together. Conflicting yields stop training. In replacement files, incomplete rows and nonnumeric measurements are excluded. Check reports/audit.json for counts and types. Retrain after replacing the CSV.

## Legacy architecture and evaluation

CSV → validation and harvest grouping → crop-stratified 80/20 split (seed 42) → training and five-fold validation → test comparison → Joblib pipeline → Streamlit.

Each fold fits its own one-hot encoder for area and crop and standard scaler for numeric inputs. The final pipelines fit on 10,504 training harvests and predict 2,626 test harvests. Small datasets fall back to unstratified splitting if necessary and skip five-fold validation below ten training samples.

- Multiple Linear Regression fits additive effects as a baseline.
- Decision Tree learns a sequence of feature thresholds.
- Random Forest averages 100 trees.
- XGBoost fits 200 successive trees with depth 6, learning rate 0.1 and subsample 0.8.

Higher test R² wins. MAE gives the average absolute error and RMSE gives extra weight to large errors. Both use hg/ha. The saved model retains its training split fit. Because the test set also determines the winner, its score may be optimistic. A separate later-year evaluation would be needed to assess forecasting. These historical associations cannot establish the effect of changing pesticide use.

## Legacy training files and expected output

- src/preprocessing.py checks the input, consolidates harvests and builds the column transformer.
- src/train_model.py prints the audit and model scores, writes reports and checks the reloaded model against all test predictions.
- models/best.joblib contains the winning pipeline. Only load trusted Joblib files.
- reports/metrics.csv lists test scores and mean validation R². R2.png, MAE.png and RMSE.png compare models. importance.json groups Random Forest importance by the six original inputs.
- src/predict.py checks each scenario and converts hg/ha to tonnes/ha by dividing by 10,000.
- app.py guards the 15 workspace pages and provides sidebar navigation. .streamlit/config.toml sets the color theme.
- requirements.txt pins the tested packages. test_project.py exercises all pages, form submission, unit conversion and invalid inputs.

For a demonstration, sign in and open Crop Yield Prediction, choose a country and crop, then press Predict Crop Yield. The form starts with the latest recorded values for that pair. Compare both output units, then change the rainfall and predict again. A warning highlights values outside the local historical range. Tree predictions can remain constant for small changes. Use Model Performance to compare errors and Data Analysis to inspect distributions.



## Review walkthrough

- Home shows validated record counts and statistics from cleaned harvests. The opening screen uses AgriVision AI branding. The application remains Yield Explorer. Enable reduced motion in your operating system to skip automatic animations.
- World Yield Map uses local Plotly boundaries from https://cdn.plot.ly/world_50m.json and a smaller fallback from https://cdn.plot.ly/world_110m.json. Choose a crop and press Play or drag the year control. The scale stays fixed for that crop. Missing years are skipped.
- Crop Yield Prediction saves the estimate. Its ring compares it with the local historical peak. The risk label checks numeric training limits only. Tree spread uses the 10th and 90th percentiles of individual Random Forest outputs and does not establish coverage for actual harvests.
- Expand Why this prediction? to see SHAP contributions relative to the model baseline. Encoded area and crop columns are summed by original feature. This explains the model's calculation only.
- Climate Simulator updates a preview without changing the saved result. Similar Past Harvests shows up to five earlier observations of the same crop across countries using standardized Euclidean distance over year, rainfall, pesticide usage and temperature.
- Crop Ranking compares all recorded crops available to the model for a country with identical numeric inputs. Soil, prices and profitability are outside its scope.
- Bulk Prediction accepts a UTF-8 CSV up to 5 MB and 10,000 rows. Download the example for exact headers. Uploads are validated before prediction. Ranking, simulator and batch results do not create history entries.


## Ask AI

Sign in and choose Ask AI in the sidebar. Offline mode uses the cleaned harvest data, saved model, SHAP and a TF-IDF search over project explanations. Try these questions.

- Compare maize and wheat in India
- What about 2012?
- Predict wheat in India
- Explain my latest prediction
- How accurate is the model?

Chat previews use the latest recorded conditions for that crop and country. Use Crop Yield Prediction for custom inputs and saved results. The assistant keeps up to 20 exchanges in session memory. Clear chat starts a new conversation. Logout clears the working context. Both leave saved exchanges in My History.

For optional free-form answers, run Ollama with a downloaded local chat model on the same computer as Streamlit, then enable Local AI chat and select a model. The app connects to 127.0.0.1 on port 11434. Unmatched questions and up to three preceding questions go to that service. It does not receive database rows automatically. Generated answers can be wrong. If the service is unavailable, offline project questions still work.


## My History and sessions

My History includes both predictions and assistant conversations. Search and date filters apply to exports. All dates are UTC. Clear actions affect all entries of the selected type for your own account, including entries hidden by filters. Use the confirmation controls carefully. Each answer is stored in assistant_history with a thread identifier, timestamp, category, source and user ID. The original Prediction History page remains available.

SQLite initializes missing tables on startup. login_sessions stores a digest, account version and expiry for each per-tab session. No password goes to session storage. Password resets invalidate prior account versions. Existing users and predictions retain their IDs. Keep yield.sqlite3 private.


## Optional archived large model rebuild

The sources folder already contains the two official archives and climate snapshot. The commands below regenerate harvests.csv, models/verified.joblib and their verification reports. Preserve your current snapshot before refreshing source files. The climate downloader skips cached responses. FAOSTAT archives may change over time.

~~~powershell
.\venv\Scripts\python.exe -m src.expand
.\venv\Scripts\python.exe -m src.train_expanded
.\venv\Scripts\python.exe -m unittest -v
~~~

For a fresh download into an empty sources folder, run these commands first.

~~~powershell
New-Item -ItemType Directory -Force sources
curl.exe -fsSL 'https://bulks-faostat.fao.org/production/Production_Crops_Livestock_E_All_Data_(Normalized).zip' -o sources/qcl.zip
curl.exe -fsSL 'https://bulks-faostat.fao.org/production/Inputs_Pesticides_Use_E_All_Data_(Normalized).zip' -o sources/use.zip
.\venv\Scripts\python.exe -m src.download_climate
~~~

## Accounts and storage on Render

SQLite stores accounts, recovery hashes, sessions and history together. Localhost and a new Render installation have separate databases. Never commit yield.sqlite3 or private backups to Git. A free web service can spin down, and files on the default filesystem can disappear on restart or redeploy.

Before changing deployment settings, back up any existing live database using SQLite backup to private storage outside the instance. A restart may erase the current file. A new disk starts empty. Restore a verified private backup before accepting registrations if the service previously had users.

For persistent SQLite on a single paid Render instance, attach a persistent disk at /var/data and set AGRIVISION_DATA_DIR to /var/data in Environment. The folder must exist and be writable. The app opens /var/data/yield.sqlite3. An environment variable alone does not provision a disk. Keep the Streamlit start command in render.yaml. Test a registration, restart and sign in again. See https://render.com/docs/disks.

Use Forgot password with your signup recovery code for an existing account. If the app shows that there are no accounts, first verify the mount and restore any required backup. Register on the hosted site if it is a fresh installation.

## Optional existing external accounts

SQLite is now the default. On a host already using external accounts, set AGRIVISION_BACKEND=postgres before deployment to keep accessing that store. Database URLs alone no longer select it. No accounts are copied between stores automatically. For SQLite use the existing project file or set AGRIVISION_DATA_DIR to its persistent directory. Relative paths are resolved from the project root. Back up the current live database before any redeploy.

### External backend configuration

Back up any existing Render SQLite database privately before changing settings or pushing a deployment. Render Free can discard local files on restart. Keep the local SQLite file out of Git. Switching storage starts with an empty PostgreSQL database unless you migrate existing data separately.

1. Create a dedicated PostgreSQL project, for example on Neon Free, near the Render web service. Copy the connection URI from Connect. Use a role that can create tables in its own database.
2. In Render, open the web service and choose Environment. Add AGRIVISION_DATABASE_URL as a secret environment variable with the complete URI. Never put it in source files, screenshots or chat. Keep the Streamlit start command. No disk is required.
3. Deploy the updated code. The first startup creates the account, session and history tables. With the URL configured, the app fails closed if PostgreSQL is unavailable. The app also accepts DATABASE_URL for a dedicated PostgreSQL database. AGRIVISION_DATABASE_URL takes precedence. With neither variable present, the app uses SQLite. The Sign-in v2 label identifies the active backend. Check private server logs for the login rejection reason. No email, password or connection string is logged.
4. Register a test account on the hosted app, save its recovery code privately, make a prediction and check the history after a restart.

The app requires certificate verification for remote PostgreSQL and reuses a small connection pool. A free web service can still take time to wake up after inactivity. See https://render.com/docs/free and https://neon.com/docs/connect/connect-from-any-app.
