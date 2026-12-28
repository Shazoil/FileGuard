@echo off
cd /d "%~dp0"
if not exist ".qt-env\Scripts\python.exe" call Install-Qt.cmd
if not exist ".qt-env\Scripts\python.exe" exit /b 1
".qt-env\Scripts\python.exe" dashboard.py
if errorlevel 1 pause
