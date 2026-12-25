# AgriVision AI deployment

1. Back up live data privately before a restart. In the intended Supabase project inspect public tables first. If profiles, predictions or assistant_history already exist, reconcile their schema before proceeding. The migration deliberately stops on name conflicts. Run supabase/migrations/202612250001_agrivision.sql once in SQL Editor. It also creates profiles for existing Auth users.
2. Enable email/password signup and email confirmation in Authentication. Set Site URL to the actual HTTPS Render app URL. Leave the signup confirmation link in place. Under Authentication → Email Templates → Reset Password, include the following body. The app verifies the code directly. No redirect or password in URL is needed.

~~~html
<p>Your AgriVision password reset code is <strong>{{ .Token }}</strong>.</p>
<p>Enter this code in Forgot password. Ignore this message if you did not request it.</p>
~~~

3. Set SUPABASE_URL to the project origin and SUPABASE_ANON_KEY to its public anon or publishable key. Use Render Environment or local .streamlit/secrets.toml. Never use admin credentials. The app accepts an optional /rest/v1/ suffix. Both values are mandatory on Render. Without either value on a local machine, the legacy offline app remains available. Partial settings fail closed. The legacy database URL is unnecessary.
4. Render build command is `python -m pip install -r requirements.txt`. Start with `python -m streamlit run app.py --server.address=0.0.0.0 --server.port=$PORT --server.headless=true`. Health check is `/_stcore/health`. Run a manual deploy after schema and environment setup.
5. Register, confirm email, sign in, make a prediction and ask a question. Log out, repeat login, then redeploy and log in again. Confirm both records survive and a different account cannot see them. Request a recovery code and test a new password. Supabase sessions are private to the running Streamlit session. Normal reruns retain login. A full browser reconnect or server restart may require signing in again.

## Import existing SQLite records

Run only on a trusted machine with the original yield.sqlite3 and the same Supabase settings. The importer uses a read-only SQLite connection, makes a new private backup under backups/ and checks its integrity. Keep those files outside Git. Each owner first signs up using the same email and confirms it. Use Forgot password if the Supabase account already exists. The old password hashes and sessions are never uploaded.

~~~powershell
.\venv\Scripts\python.exe -m src.migrate_history
~~~

Enter that owner's email and new Supabase password at the prompts. Run once per owner for this source database. The import requires an exact normalized match to a verified identity and prints the numeric ID to UUID mapping. It fills missing profile fields and verifies imported legacy IDs. Repeating a partially completed import skips existing IDs. Do not combine multiple unrelated SQLite files with overlapping record IDs. Unavailable accounts or records cannot be restored without a backup.

## References

[Supabase Python Auth](https://supabase.com/docs/reference/python/auth-signup), [email templates](https://supabase.com/docs/guides/auth/auth-email-templates), [OTP verification](https://supabase.com/docs/reference/python/auth-verifyotp), [row-level security](https://supabase.com/docs/guides/database/postgres/row-level-security).
