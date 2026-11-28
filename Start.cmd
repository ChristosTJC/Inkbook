@echo off
setlocal
where python >nul 2>nul
if errorlevel 1 (
  py -3 -X utf8 "%~dp0notebook.py" open
) else (
  python -X utf8 "%~dp0notebook.py" open
)
if errorlevel 1 pause
