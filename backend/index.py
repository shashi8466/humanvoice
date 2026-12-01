"""
Vercel entrypoint for the backend service (vercel.json: "entrypoint": "index:app").

The application imports itself as the package `backend` (``from backend.app...``). Vercel runs a service
with its `root` ("backend/") as the working directory, and it is not documented whether the repository root
- the folder that contains `backend/` - is importable. This file makes `backend` resolve in both cases by
registering this directory as the `backend` package when it is not already importable.

Run locally exactly as before:  python -m uvicorn backend.app.main:app   (this file is not involved).
"""
import importlib
import os
import sys
import types

_HERE = os.path.dirname(os.path.abspath(__file__))

try:
    importlib.import_module("backend")   # repo root is importable (local runs, Docker): nothing to do
except ModuleNotFoundError:
    _pkg = types.ModuleType("backend")
    _pkg.__path__ = [_HERE]          # `backend.app.main` -> <this directory>/app/main.py
    _pkg.__file__ = os.path.join(_HERE, "__init__.py")
    sys.modules["backend"] = _pkg

try:
    from backend.app.main import app  # noqa: E402  (FastAPI instance; routes are mounted under /api)
except Exception as _exc:  # startup failed (typically a missing environment variable)
    import re
    import traceback

    traceback.print_exc()  # full details go to the Vercel runtime logs

    # Serve a clear, actionable JSON error for every /api request instead of an opaque
    # "500 FUNCTION_INVOCATION_FAILED". Credentials inside URLs are masked before anything is shown.
    _msg = re.sub(r"://[^/\s:@]+:[^@\s]+@", "://***:***@", f"{type(_exc).__name__}: {_exc}")[:400]

    from fastapi import FastAPI
    from fastapi.responses import JSONResponse

    app = FastAPI(title="VoiceVerse AI (failed to start)")

    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"])
    async def _startup_failed(path: str):
        return JSONResponse(
            status_code=503,
            content={"detail": f"The backend failed to start: {_msg} "
                               f"- check the environment variables in Vercel (Settings > Environment Variables) "
                               f"and the runtime logs, then redeploy."},
        )

__all__ = ["app"]
