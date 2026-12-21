@echo off
cd /d "%~dp0"
title Voyago Travel Agency

python --version >nul 2>&1
if errorlevel 1 (
    echo Python is not installed or not on PATH.
    echo Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
    pause
    exit /b 1
)

python -c "import flask" >nul 2>&1
if errorlevel 1 (
    echo Installing Flask - this only happens the first time...
    python -m pip install -r requirements.txt
    if errorlevel 1 (
        echo Could not install Flask. Check the internet connection and try again.
        pause
        exit /b 1
    )
)

echo Starting the app at http://127.0.0.1:5000
start "" http://127.0.0.1:5000
python app.py
pause
