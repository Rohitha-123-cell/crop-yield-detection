"""Owner-run import on a trusted computer with the original SQLite file."""
import getpass
import sqlite3
import time
from contextlib import closing
from .database import DB, ROOT
from .supa import client, config


def migrate(local, sdk, email):
    verified = sdk.auth.get_user().user
    if not verified.email_confirmed_at or verified.email.strip().lower() != email:
        raise ValueError("Confirm the matching email in Supabase first.")
    users = local.execute("SELECT id,name,phone FROM users WHERE lower(trim(email))=?", (email,)).fetchall()
    if len(users) != 1:
        raise ValueError("Expected exactly one matching local account.")
    old = users[0]
    uid = str(verified.id)
    print("SQLite ID",old["id"],"-> Supabase UUID",uid)
    profile = sdk.table("profiles").select("*").eq("id",uid).single().execute().data
    missing = {k:old[k] for k in ("name","phone") if not profile.get(k)}
    if missing:
        sdk.auth.update_user({"data":missing})
    for table,key in (("predictions","owner"),("assistant_history","user_id")):
        batch = []
        for row in local.execute(f"SELECT * FROM {table} WHERE {key}=? ORDER BY id",(old["id"],)):
            record = dict(row)
            record["legacy_id"] = record.pop("id")
            record[key] = uid
            batch.append(record)
        for start in range(0,len(batch),200):
            part = batch[start:start+200]
            ids = [r["legacy_id"] for r in part]
            def stored():
                return sdk.table(table).select("legacy_id").eq(key,uid).in_("legacy_id",ids).execute().data
            done = {r["legacy_id"] for r in stored()}
            pending = [r for r in part if r["legacy_id"] not in done]
            if pending:
                sdk.table(table).insert(pending).execute()
            if len(stored()) != len(ids):
                raise RuntimeError("Import verification failed")
        print(table, len(batch), "verified")


def main():
    settings = config()
    if not settings or not DB.is_file():
        raise SystemExit("Set Supabase settings and locate the original SQLite file.")
    folder = ROOT/"backups"
    folder.mkdir(exist_ok=True)
    backup = folder/f"before_import_{time.time_ns()}.sqlite3"
    with closing(sqlite3.connect(DB.as_uri()+"?mode=ro",uri=True)) as original, closing(sqlite3.connect(backup)) as local:
        original.backup(local)
        if local.execute("pragma integrity_check").fetchone()[0] != "ok":
            raise SystemExit("Backup integrity failed")
        local.row_factory = sqlite3.Row
        email = input("Verified account email: ").strip().lower()
        sdk = client(settings)
        sdk.auth.sign_in_with_password({"email":email,"password":getpass.getpass("Supabase password: ")})
        try:
            migrate(local,sdk,email)
        finally:
            sdk.auth.sign_out({"scope":"local"})


if __name__ == "__main__":
    main()
