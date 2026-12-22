@echo off
cd /d "%~dp0"
if not exist violet_eye.py echo FEHLER: violet_eye.py liegt nicht in diesem Ordner.& goto end
if not exist .venv\Scripts\python.exe py -3.12 -m venv .venv
if not exist .venv\Scripts\python.exe echo FEHLER: Python 3.12 wurde nicht gefunden.& goto end
.venv\Scripts\python -m pip install pygame numpy
if errorlevel 1 goto end
.venv\Scripts\python violet_eye.py
:end
echo.
pause
