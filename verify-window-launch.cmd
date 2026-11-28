@echo off
setlocal
cd /d "%~dp0"
echo Comparing headed pipe and normal-window startup in temporary local profiles.
echo Native webdriver getter is measured; no property injection, no rebuild.
python tools\verify_window_launch.py
if errorlevel 1 (
  echo FAILED. Read outputs\window-launch-acceptance-latest.json.
  pause
  exit /b 1
)
echo PASS within local startup scope. BrowserScan verdict must be checked separately.
pause
exit /b 0
