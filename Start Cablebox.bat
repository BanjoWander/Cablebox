@echo off
cd /d "%~dp0"
set "PATH=%~dp0tools;%PATH%"
title Cablebox 1.0 RC1 - Local recorder
where py >nul 2>nul
if %errorlevel% equ 0 (
  py -3 cablebox.py
) else (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Python 3 is required. Install it from https://www.python.org/downloads/windows/
    pause
    exit /b 1
  )
  python cablebox.py
)
echo.
echo Cablebox has stopped.
pause
