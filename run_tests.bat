@echo off
echo ========================================================
echo  Running VoiceVerse AI Full Test Suite
echo ========================================================
cd /d "%~dp0"
set PYTHONPATH=.
backend\.venv\Scripts\pytest.exe -p no:asyncio backend\tests\test_api.py -v
pause

