@echo off
cd /d "%~dp0"
where pyw >nul 2>nul && (start "" pyw -3 "%~dp0main.py" & exit /b)
where pythonw >nul 2>nul && (start "" pythonw "%~dp0main.py" & exit /b)
echo K5 Studio needs Python 3.10 or newer, free from https://www.python.org/downloads/
echo Install it, then open this file again.
pause
