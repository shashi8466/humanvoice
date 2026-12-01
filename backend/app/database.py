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
    echo=False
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

    # Check if demo/admin user exists, if not seed it with default credits
    db = SessionLocal()
    try:
        from backend.app.models.user import User, UsageCredits
        from backend.app.utils.security import get_password_hash
        
        demo_user = db.query(User).filter(User.email == "demo@voiceverse.ai").first()
        if not demo_user:
            demo_user = User(
                email="demo@voiceverse.ai",
                hashed_password=get_password_hash("DemoPass123!"),
                full_name="Demo Creator",
                is_active=True,
                is_verified=True
            )
            db.add(demo_user)
            db.flush()
            
            credits = UsageCredits(
                user_id=demo_user.id,
                available_credits=10000,
                used_credits=0,
                tier="pro"
            )
            db.add(credits)
            db.commit()
    except Exception as e:
        db.rollback()
        print(f"Notice during DB initialization: {e}")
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


