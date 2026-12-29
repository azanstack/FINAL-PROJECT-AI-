@echo off
cd /d "%~dp0"
if not exist .venv (where py >nul 2>nul && (py -3 -m venv .venv) || (python -m venv .venv))
if not exist .venv\Scripts\activate.bat (echo Install Python 3.10 or newer from python.org & pause & exit /b 1)
call .venv\Scripts\activate.bat
pip install -r requirements.txt || (pause & exit /b 1)
pip install -r requirements-extra.txt || echo Dataset tools could not be installed. The app will still run.
if not exist dataset\summary.json python dataset\analyze.py
python app.py
pause
