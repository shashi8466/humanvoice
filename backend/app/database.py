import os
from sqlalchemy import create_engine, event
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker
from backend.app.config import settings

# Fix sqlite URL if relative
database_url = settings.DATABASE_URL
connect_args = {}
if database_url.startswith("sqlite"):
    connect_args = {"check_same_thread": False}

engine = create_engine(
    database_url,
    connect_args=connect_args,
    echo=False,
    pool_pre_ping=True,  # drop dead connections (hosted Postgres closes idle ones)
)

# Enable SQLite foreign key enforcement
if database_url.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from backend.app.models import user, voice, audio, video, job
    Base.metadata.create_all(bind=engine)

    # One-time correction: profiles from the legacy 'free_neural' engine (stock Edge TTS voice +
    # pitch/EQ) and sandbox test voices were stored as 'ready' although nothing was cloned.
    # Mark them honestly so they can't be previewed/used until re-cloned.
    from sqlalchemy import text as _sql
    try:
        with engine.begin() as conn:
            conn.execute(_sql(
                "UPDATE voice_profiles SET status = 'not_cloned' "
                "WHERE provider IN ('free_neural', 'free', 'local', 'edge', 'sandbox', 'mock') "
                "AND status = 'ready'"
            ))
    except Exception as e:
        print(f"Notice during voice status migration: {e}")

    # Additive column migration (create_all never alters existing tables).
    try:
        from sqlalchemy import inspect as _inspect
        cols = {c["name"] for c in _inspect(engine).get_columns("video_projects")}
        for col, typ in (("narration_audio_path", "TEXT"), ("music_audio_path", "TEXT"), ("narration_meta", "JSON"),
                         ("media_info", "JSON"), ("narration_draft", "JSON")):
            if col not in cols:
                with engine.begin() as conn:
                    conn.execute(_sql(f"ALTER TABLE video_projects ADD COLUMN {col} {typ}"))
    except Exception as e:
        print(f"Notice during video_projects migration: {e}")
    try:
        from sqlalchemy import inspect as _inspect
        cols = {c["name"] for c in _inspect(engine).get_columns("voice_profiles")}
        if "accuracy_report" not in cols:
            with engine.begin() as conn:
                conn.execute(_sql("ALTER TABLE voice_profiles ADD COLUMN accuracy_report JSON"))
    except Exception as e:
        print(f"Notice during voice_profiles migration: {e}")

    try:
        from sqlalchemy import inspect as _inspect
        cols = {c["name"] for c in _inspect(engine).get_columns("users")}
        if "is_admin" not in cols:
            with engine.begin() as conn:
                conn.execute(_sql("ALTER TABLE users ADD COLUMN is_admin BOOLEAN NOT NULL DEFAULT FALSE"))
    except Exception as e:
        print(f"Notice during users migration: {e}")

    _seed_admin()


def _seed_admin():
    """Create the first administrator from ADMIN_EMAIL / ADMIN_PASSWORD - only while no admin exists."""
    if not (settings.ADMIN_EMAIL.strip() and settings.ADMIN_PASSWORD):
        return
    db = SessionLocal()
    try:
        from backend.app.models.user import User, UsageCredits
        from backend.app.utils.security import get_password_hash
        if db.query(User).filter(User.is_admin == True).first():  # noqa: E712
            return  # an admin already exists (possibly with changed credentials): never recreate
        email = settings.ADMIN_EMAIL.strip().lower()
        user = db.query(User).filter(User.email == email).first()
        if user:
            user.is_admin = True
        else:
            user = User(email=email, hashed_password=get_password_hash(settings.ADMIN_PASSWORD),
                        full_name=settings.ADMIN_NAME, is_active=True, is_verified=True, is_admin=True)
            db.add(user)
            db.flush()
            db.add(UsageCredits(user_id=user.id, available_credits=100000, used_credits=0, tier="pro"))
        db.commit()
    except Exception as e:
        db.rollback()
        print(f"Notice during admin initialization: {e}")
    finally:
        db.close()


def configure_database(new_url: str):
    """
    Rebinds SQLAlchemy engine and SessionLocal to a new database URL (e.g. Supabase PostgreSQL)
    and initializes all tables.
    """
    global engine, SessionLocal, database_url
    database_url = new_url
    connect_args = {}
    if database_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
    
    engine = create_engine(database_url, connect_args=connect_args, echo=False)
    SessionLocal.configure(bind=engine)
    init_db()


