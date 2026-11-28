@echo off
cd /d "%~dp0"
python -c "import sys, tkinter; assert sys.version_info[:2] == (3, 12), 'Python 3.12 with Tk is required'"
if errorlevel 1 (
  echo Python 3.12 with Tk is required.
  pause
  exit /b 1
)
python -m exradrect %*
set "EXRADRECT_EXIT=%errorlevel%"
if not "%EXRADRECT_EXIT%"=="0" pause
exit /b %EXRADRECT_EXIT%
