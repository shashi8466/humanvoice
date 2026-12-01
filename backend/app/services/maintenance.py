"""
Startup maintenance: recover from interrupted work and clean temporary files safely.

- Jobs left 'queued'/'processing' by a server restart can never finish; mark them failed with a clear
  message (otherwise the UI would poll them forever) and reset their projects.
- Remove stale temporary files ONLY from known temporary locations/prefixes. User uploads, voice
  recordings, cloned voices and exported videos are never touched.
"""
import glob
import logging
import os
import time
from datetime import datetime

from backend.app.config import settings

logger = logging.getLogger("voiceverse.maintenance")

TEMP_MAX_AGE_S = 6 * 3600
# (directory relative to STORAGE_DIR, filename glob) of files that are only ever temporary
TEMP_PATTERNS = [
    ("temp", "*"),
    ("voice_profiles", "tmp_*"),        # engine voice-isolation scratch files
    ("audio", "dub_seg_*"),             # per-segment dubbing audio (normally deleted after render)
]


_primary_lock_handle = None  # kept open for the life of the process; the OS releases it if we die


def acquire_primary_lock() -> bool:
    """
    True only for the FIRST live backend process. A second process started while one is already running
    (e.g. start_all.bat clicked twice - it fails to bind the port but still imports the app) must NOT run
    startup recovery: it would mark the live server's running jobs as 'interrupted by a restart'.
    The lock is an OS file lock, so it is released automatically even if the primary crashes.
    """
    global _primary_lock_handle
    path = os.path.join(os.path.abspath(settings.STORAGE_DIR), ".backend.lock")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fh = open(path, "a+")
    try:
        fh.seek(0, os.SEEK_END)
        if fh.tell() == 0:
            fh.write("backend")
            fh.flush()
        fh.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        fh.close()
        return False
    _primary_lock_handle = fh
    return True


def recover_interrupted_jobs(SessionLocal) -> int:
    from backend.app.models.job import GenerationJob
    from backend.app.models.video import VideoProject
    db = SessionLocal()
    try:
        stuck = db.query(GenerationJob).filter(GenerationJob.status.in_(["queued", "processing"])).all()
        for j in stuck:
            j.status = "failed"
            j.error_message = "Interrupted by a server restart before it finished. Please run it again."
            j.completed_at = datetime.utcnow()
        projects = db.query(VideoProject).filter(VideoProject.processing_status == "processing").all()
        for p in projects:
            p.processing_status = "failed" if not p.final_video_path else "completed"
        db.commit()
        if stuck or projects:
            logger.warning("Recovered %d interrupted job(s) and %d project(s) after restart", len(stuck), len(projects))
        return len(stuck)
    finally:
        db.close()


def cleanup_superseded_videos(SessionLocal, max_age_s: int = 3600) -> int:
    """
    Remove generated videos (narr_/mix_/dubbed_) that no project references any more and that are older
    than `max_age_s` (superseded exports kept for a grace period so open players don't hit 404s).
    Never touches uploads (vid_*) or any video a project still points at.
    """
    from backend.app.models.video import VideoProject
    video_dir = os.path.join(os.path.realpath(settings.STORAGE_DIR), "video")
    if not os.path.isdir(video_dir):
        return 0
    db = SessionLocal()
    try:
        referenced = {os.path.normcase(os.path.realpath(p.final_video_path))
                      for p in db.query(VideoProject).all() if p.final_video_path}
    finally:
        db.close()
    now, removed = time.time(), 0
    for name in os.listdir(video_dir):
        if not name.startswith(("narr_", "mix_", "dubbed_")) or not name.lower().endswith(".mp4"):
            continue
        path = os.path.join(video_dir, name)
        try:
            if os.path.normcase(os.path.realpath(path)) not in referenced and now - os.path.getmtime(path) > max_age_s:
                os.remove(path)
                removed += 1
        except OSError:
            pass
    if removed:
        logger.info("Removed %d superseded export video(s)", removed)
    return removed


def cleanup_temp_files(max_age_s: int = TEMP_MAX_AGE_S) -> int:
    root = os.path.realpath(settings.STORAGE_DIR)
    now, removed = time.time(), 0
    for sub, pattern in TEMP_PATTERNS:
        for path in glob.glob(os.path.join(root, sub, pattern)):
            try:
                if os.path.isfile(path) and now - os.path.getmtime(path) > max_age_s:
                    os.remove(path)
                    removed += 1
            except OSError:
                pass
    if removed:
        logger.info("Removed %d stale temporary file(s)", removed)
    return removed
