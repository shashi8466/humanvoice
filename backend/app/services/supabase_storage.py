"""
Durable file storage in Supabase Storage (private bucket).

The app still works on local files (FFmpeg and the voice engine need real paths), and this module keeps the
bucket in step with them:
  * a background thread uploads every new/changed audio, video and voice-sample file (``audio/``, ``video/``,
    ``voices/``) to the bucket under the same relative key, remembering what it has already uploaded;
  * ``ensure_local`` downloads a file from the bucket when it is missing locally (a new machine, a wiped disk,
    a different server), so playback, downloads and re-rendering keep working;
  * deleting a file through StorageService also removes it from the bucket.

Needs SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY (server side only - never sent to the browser).
Supabase's free plan caps a single object at 50 MB; larger files stay local and are logged.
"""
import json
import logging
import mimetypes
import os
import threading
import time
from typing import Dict, Optional, Tuple
from urllib.parse import quote

import httpx

from backend.app.config import settings

log = logging.getLogger("voiceverse.storage")

SYNC_DIRS = ("audio", "video", "voices")
SKIP_SUFFIXES = (".tmp", ".part", ".partial", ".lock")
SETTLE_SECONDS = 5          # don't upload a file that was modified moments ago (may still be written)
SCAN_INTERVAL_SECONDS = 20
MAX_OBJECT_BYTES = 50 * 1024 * 1024

_state_lock = threading.Lock()
_synced: Dict[str, Tuple[float, int]] = {}
_too_big: set = set()
_started = False
_bucket_ready = False
_last_error: Optional[str] = None


def enabled() -> bool:
    return bool(settings.SUPABASE_STORAGE_ENABLED and settings.SUPABASE_URL.strip() and settings.SUPABASE_SERVICE_ROLE_KEY.strip())


def _base() -> str:
    return settings.SUPABASE_URL.rstrip("/") + "/storage/v1"


def _headers(extra: Optional[dict] = None) -> dict:
    key = settings.SUPABASE_SERVICE_ROLE_KEY.strip()
    h = {"apikey": key, "Authorization": f"Bearer {key}"}
    if extra:
        h.update(extra)
    return h


def _root() -> str:
    return os.path.realpath(settings.STORAGE_DIR)


def key_for(path: str) -> Optional[str]:
    """Bucket key (relative path under STORAGE_DIR, e.g. 'video/abc.mp4') for a local path, or None if not syncable."""
    rel = os.path.relpath(os.path.realpath(path), _root()).replace("\\", "/")
    if rel.startswith("..") or rel.split("/")[0] not in SYNC_DIRS:
        return None
    if rel.lower().endswith(SKIP_SUFFIXES):
        return None
    return rel


def _key_for_any_machine(path: str) -> Optional[str]:
    """Like key_for, but also understands absolute paths saved by another machine (".../storage/video/x.mp4")."""
    k = key_for(path)
    if k:
        return k
    parts = os.path.normpath(path).replace("\\", "/").split("/")
    if len(parts) >= 2 and parts[-2] in SYNC_DIRS:
        return f"{parts[-2]}/{parts[-1]}"
    return None


def _url(key: str) -> str:
    return f"{_base()}/object/{settings.SUPABASE_STORAGE_BUCKET}/{quote(key)}"


def ensure_bucket() -> bool:
    global _bucket_ready, _last_error
    if _bucket_ready:
        return True
    try:
        r = httpx.post(f"{_base()}/bucket", headers=_headers({"Content-Type": "application/json"}), timeout=30,
                       json={"id": settings.SUPABASE_STORAGE_BUCKET, "name": settings.SUPABASE_STORAGE_BUCKET, "public": False})
        if r.status_code in (200, 201) or "already exists" in r.text.lower() or r.status_code == 409:
            _bucket_ready = True
            _last_error = None
            return True
        _last_error = f"bucket create failed ({r.status_code}): {r.text[:200]}"
    except Exception as e:  # network down etc.
        _last_error = f"bucket create failed: {e}"
    log.warning("Supabase Storage: %s", _last_error)
    return False


def upload(path: str) -> bool:
    """Upload one local file (upsert). Returns True when stored in the bucket."""
    global _last_error
    key = key_for(path)
    if not key or not os.path.isfile(path):
        return False
    size = os.path.getsize(path)
    if size > MAX_OBJECT_BYTES:
        if key not in _too_big:
            _too_big.add(key)
            log.warning("Supabase Storage: %s is %.0f MB, over the 50 MB single-object limit; kept locally only.", key, size / 1048576)
        return False
    if not ensure_bucket():
        return False
    ctype = mimetypes.guess_type(path)[0] or "application/octet-stream"
    try:
        with open(path, "rb") as f:
            r = httpx.post(_url(key), content=f.read(), timeout=300,
                           headers=_headers({"Content-Type": ctype, "x-upsert": "true", "cache-control": "60"}))
        if r.status_code in (200, 201):
            _last_error = None
            return True
        _last_error = f"upload of {key} failed ({r.status_code}): {r.text[:200]}"
    except Exception as e:
        _last_error = f"upload of {key} failed: {e}"
    log.warning("Supabase Storage: %s", _last_error)
    return False


def delete(path: str) -> None:
    """Remove a file's copy from the bucket (best effort, in the background)."""
    key = _key_for_any_machine(path)
    if not (enabled() and key):
        return
    with _state_lock:
        _synced.pop(key, None)

    def _run():
        try:
            httpx.request("DELETE", f"{_base()}/object/{settings.SUPABASE_STORAGE_BUCKET}",
                          headers=_headers({"Content-Type": "application/json"}), json={"prefixes": [key]}, timeout=30)
        except Exception as e:
            log.warning("Supabase Storage: delete of %s failed: %s", key, e)
    threading.Thread(target=_run, daemon=True).start()


def ensure_local(path: Optional[str]) -> bool:
    """Make sure ``path`` exists locally, downloading it from the bucket if needed. True when the file is there."""
    if not path:
        return False
    if os.path.exists(path):
        return True
    if not enabled():
        return False
    key = _key_for_any_machine(path)
    if not key:
        return False
    dest = os.path.join(_root(), *key.split("/"))
    return download(key, dest)


def download(key: str, dest: str) -> bool:
    global _last_error
    try:
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".part"
        with httpx.stream("GET", _url(key), headers=_headers(), timeout=300) as r:
            if r.status_code != 200:
                return False
            with open(tmp, "wb") as f:
                for chunk in r.iter_bytes(1024 * 1024):
                    f.write(chunk)
        os.replace(tmp, dest)
        st = os.stat(dest)
        with _state_lock:
            _synced[key] = (st.st_mtime, st.st_size)   # it came from the bucket: nothing to upload
        return True
    except Exception as e:
        _last_error = f"download of {key} failed: {e}"
        log.warning("Supabase Storage: %s", _last_error)
        return False


# ---- background mirroring -------------------------------------------------------------------------------

def _state_file() -> str:
    return os.path.join(_root(), ".supabase_sync.json")


def _load_state():
    try:
        with open(_state_file(), "r", encoding="utf-8") as f:
            raw = json.load(f)
        with _state_lock:
            _synced.update({k: (float(v[0]), int(v[1])) for k, v in raw.items()})
    except (OSError, ValueError):
        pass


def _save_state():
    try:
        with _state_lock:
            snapshot = dict(_synced)
        tmp = _state_file() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(snapshot, f)
        os.replace(tmp, _state_file())
    except OSError:
        pass


def sync_once() -> int:
    """Upload every new or changed file. Returns the number uploaded."""
    uploaded = 0
    root = _root()
    for category in SYNC_DIRS:
        folder = os.path.join(root, category)
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            path = os.path.join(folder, name)
            try:
                st = os.stat(path)
            except OSError:
                continue
            if not os.path.isfile(path) or time.time() - st.st_mtime < SETTLE_SECONDS:
                continue
            key = key_for(path)
            if not key:
                continue
            sig = (st.st_mtime, st.st_size)
            with _state_lock:
                if _synced.get(key) == sig:
                    continue
            if upload(path):
                with _state_lock:
                    _synced[key] = sig
                uploaded += 1
                _save_state()
    return uploaded


def _loop():
    _load_state()
    while True:
        try:
            if ensure_bucket():
                n = sync_once()
                if n:
                    log.info("Supabase Storage: uploaded %d file(s)", n)
        except Exception:
            log.exception("Supabase Storage sync failed")
        time.sleep(SCAN_INTERVAL_SECONDS)


def start_background_sync() -> None:
    global _started
    if _started or not enabled():
        return
    _started = True
    threading.Thread(target=_loop, name="supabase-storage-sync", daemon=True).start()
    log.info("Supabase Storage sync started (bucket '%s').", settings.SUPABASE_STORAGE_BUCKET)


def status() -> dict:
    with _state_lock:
        n = len(_synced)
    return {"enabled": enabled(), "bucket": settings.SUPABASE_STORAGE_BUCKET, "files_synced": n, "last_error": _last_error}
