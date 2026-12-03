r"""
Put this computer's studio on the internet (free) so the Vercel site can use it for video and voice work.

    backend\.venv\Scripts\python.exe -m backend.scripts.publish_tunnel

Starts a free Cloudflare quick tunnel to the local backend (http://localhost:8000), then publishes the tunnel's
address as backend.json in a public Supabase Storage bucket ('voiceverse-config'). The website reads that file;
when this computer is off the file says so and the site falls back to its basic mode (sign-in, settings).
Leave this window open while people should be able to use the studio.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time

import httpx

from backend.app.config import settings

BUCKET = "voiceverse-config"
LOCAL_URL = os.environ.get("STUDIO_LOCAL_URL", "http://localhost:8000")


def _headers(extra=None):
    key = settings.SUPABASE_SERVICE_ROLE_KEY.strip()
    h = {"apikey": key, "Authorization": f"Bearer {key}"}
    h.update(extra or {})
    return h


def _storage():
    return settings.SUPABASE_URL.rstrip("/") + "/storage/v1"


def ensure_public_bucket():
    r = httpx.post(f"{_storage()}/bucket", headers=_headers({"Content-Type": "application/json"}), timeout=30,
                   json={"id": BUCKET, "name": BUCKET, "public": True})
    if r.status_code not in (200, 201, 409) and "already exists" not in r.text.lower():
        raise RuntimeError(f"Could not create the '{BUCKET}' bucket: {r.status_code} {r.text[:200]}")
    # Make sure an existing bucket is public too
    httpx.put(f"{_storage()}/bucket/{BUCKET}", headers=_headers({"Content-Type": "application/json"}), timeout=30,
              json={"public": True})


def publish(url):
    body = json.dumps({"url": url, "updated": int(time.time())}).encode()
    r = httpx.post(f"{_storage()}/object/{BUCKET}/backend.json", content=body, timeout=30,
                   headers=_headers({"Content-Type": "application/json", "x-upsert": "true", "cache-control": "no-cache"}))
    if r.status_code not in (200, 201):
        print(f"  ! could not publish address: {r.status_code} {r.text[:200]}")
        return False
    return True


def find_cloudflared():
    exe = shutil.which("cloudflared")
    if exe:
        return exe
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if base:
            cand = os.path.join(base, "cloudflared", "cloudflared.exe")
            if os.path.exists(cand):
                return cand
    return None


def main() -> int:
    if not (settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY):
        print("SUPABASE_URL / SUPABASE_SERVICE_ROLE_KEY are missing in backend/.env")
        return 1
    exe = find_cloudflared()
    if not exe:
        print("cloudflared is not installed. Install it with:  winget install --id Cloudflare.cloudflared")
        return 1
    ensure_public_bucket()
    print("Starting the free tunnel to", LOCAL_URL, flush=True)
    failures = 0
    try:
        while True:
            proc = subprocess.Popen([exe, "tunnel", "--no-autoupdate", "--url", LOCAL_URL],
                                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
            url = None
            for line in proc.stdout:
                if "ERR" in line or "failed" in line.lower():
                    print("  cloudflared:", line.strip()[:200], flush=True)
                m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
                if m and not url:
                    url = m.group(0)
                    ok = publish(url)
                    print(f"\n  Studio is ONLINE at {url}" + ("" if ok else "  (address not published!)"), flush=True)
                    print("  The website now uses this computer for video and voice work. Keep this window open.\n")
            proc.wait()
            # Cloudflare rate-limits new quick tunnels (HTTP 429): back off instead of hammering it.
            wait = 30 if url else min(300, 60 * (failures + 1))
            failures = 0 if url else failures + 1
            print(f"Tunnel not running; marking the studio offline and retrying in {wait} s...", flush=True)
            publish(None)
            time.sleep(wait)
    except KeyboardInterrupt:
        pass
    finally:
        try:
            publish(None)
            print("Studio marked offline.")
        except Exception:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
