@echo off
cd /d "%~dp0"
if not exist .venv\Scripts\activate.bat (echo Run run.bat first. & pause & exit /b 1)
call .venv\Scripts\activate.bat
if not exist dataset\summary.json python dataset\analyze.py
pip install pyinstaller || (pause & exit /b 1)
pyinstaller --noconfirm --onefile --name CVBuilder --add-data "templates;templates" --add-data "dataset;dataset" --collect-all reportlab app.py || (pause & exit /b 1)
echo Your program is dist\CVBuilder.exe
pause
