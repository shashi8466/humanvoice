@echo off
echo ========================================================
echo  Launching VoiceVerse AI Studio (Backend + Frontend)
echo ========================================================
cd /d "%~dp0"
start "VoiceVerse Voice Engine" cmd /k ""%~dp0start_voice_engine.bat""
start "VoiceVerse Backend" cmd /k ""%~dp0start_backend.bat""
timeout /t 3 /nobreak >nul
start "VoiceVerse Public Tunnel" cmd /k ""%~dp0start_public.bat""
start "VoiceVerse Frontend" cmd /k ""%~dp0start_frontend.bat""
echo.
echo Both servers are launching in separate windows!
echo Voice engine: http://127.0.0.1:8100/health  (free local voice cloning)
echo Backend:  http://localhost:8000/docs
echo Frontend: http://localhost:3000
echo.
pause
