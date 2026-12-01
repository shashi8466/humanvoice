@echo off
echo ========================================================
echo  Starting VoiceVerse Local Voice Engine (OmniVoice)
echo  Free, local voice cloning - http://127.0.0.1:8100
echo  First start loads the model (about 1 minute on CPU).
echo  If the engine ever crashes it restarts automatically.
echo ========================================================
cd /d "%~dp0"
if not exist "%~dp0voice_engine\.venv\Scripts\python.exe" (
  echo Voice engine is not installed. See README section "Local Voice Engine".
  pause
  exit /b 1
)
set "HF_HUB_DISABLE_XET=1"
set "PYTHONFAULTHANDLER=1"
:run
"%~dp0voice_engine\.venv\Scripts\python.exe" -X faulthandler "%~dp0voice_engine\server.py"
echo.
echo [%date% %time%] The voice engine stopped (exit code %errorlevel%). Restarting in 5 seconds... (close this window to stop)
timeout /t 5 /nobreak >nul
goto run
