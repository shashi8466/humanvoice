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

from backend.app.main import app  # noqa: E402  (FastAPI instance; routes are mounted under /api)

__all__ = ["app"]
