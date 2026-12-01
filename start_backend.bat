@echo off
echo ========================================================
echo  Starting VoiceVerse AI Backend (FastAPI + Uvicorn)
echo ========================================================
cd /d "%~dp0"
set "PYTHONPATH=%~dp0"
"%~dp0backend\.venv\Scripts\python.exe" -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000
pause
