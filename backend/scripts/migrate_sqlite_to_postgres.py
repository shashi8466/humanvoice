"""
Copy your existing local data (voice_studio.db) into Supabase Postgres.

    backend\.venv\Scripts\python.exe -m backend.scripts.migrate_sqlite_to_postgres

Reads the SQLite file given by SQLITE_PATH (default ./voice_studio.db) and writes to DATABASE_URL (from
backend/.env). Safe to re-run: rows whose primary key already exists in the target are skipped.
Files (audio/video) are uploaded to Supabase Storage automatically when the backend runs.
"""
import os
import sys

from sqlalchemy import create_engine, select, inspect

from backend.app.config import settings


def main() -> int:
    target_url = settings.DATABASE_URL
    if target_url.startswith("sqlite"):
        print("DATABASE_URL still points to SQLite. Put your Supabase Postgres connection string in backend/.env first.")
        return 1
    src_path = os.environ.get("SQLITE_PATH", "voice_studio.db")
    if not os.path.exists(src_path):
        print(f"No SQLite database found at {src_path}; nothing to migrate.")
        return 0

    from backend.app.database import Base, engine as target
    from backend.app.models import user, voice, audio, video, job  # noqa: F401  (register tables)
    Base.metadata.create_all(bind=target)

    source = create_engine("sqlite:///" + os.path.abspath(src_path).replace("\\", "/"))
    src_tables = set(inspect(source).get_table_names())
    total = 0
    for table in Base.metadata.sorted_tables:          # parents before children
        if table.name not in src_tables:
            continue
        pk = [c.name for c in table.primary_key.columns]
        with source.connect() as s, target.begin() as t:
            existing = {tuple(r) for r in t.execute(select(*[table.c[c] for c in pk]))}
            cols = {c.name for c in table.columns}
            rows = []
            for row in s.execute(select(table)).mappings():
                data = {k: v for k, v in row.items() if k in cols}
                if tuple(data[c] for c in pk) not in existing:
                    rows.append(data)
            if rows:
                t.execute(table.insert(), rows)
            print(f"{table.name}: copied {len(rows)} row(s)")
            total += len(rows)
    print(f"Done. {total} row(s) copied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
