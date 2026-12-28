@echo off
cd /d "%~dp0"
if not exist ".qt-env\Scripts\python.exe" (
  python -m venv .qt-env
  if errorlevel 1 goto fail
)
".qt-env\Scripts\python.exe" -m pip install --only-binary=:all: PySide6-Essentials==6.12.1
if errorlevel 1 goto fail
".qt-env\Scripts\python.exe" -c "from PySide6 import QtCore, QtWidgets; print('Ready - Qt',QtCore.qVersion())"
if errorlevel 1 goto fail
pause
exit /b 0
:fail
echo Setup failed. Please share the error above.
pause
exit /b 1
