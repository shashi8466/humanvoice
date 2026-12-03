@echo off
echo ========================================================
echo  Put the studio online (free) for the website
echo  Keep this window open while people should use it.
echo ========================================================
cd /d "%~dp0"
"%~dp0backend\.venv\Scripts\python.exe" -m backend.scripts.publish_tunnel
pause
