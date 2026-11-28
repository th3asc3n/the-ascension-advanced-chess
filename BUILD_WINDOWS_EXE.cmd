@echo off
cd /d "%~dp0"
.venv\Scripts\python.exe build_windows.py
if errorlevel 1 exit /b 1
echo The Ascension Advanced Chess v1.1.2 built.
