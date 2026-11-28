@echo off
setlocal
cd /d "%~dp0"
echo Rechecking memory and GPU APIs. No Chromium rebuild is required.
echo Existing profiles are not used. Other verified capabilities are preserved.
python tools\verify_native_core.py --headed --register
if errorlevel 1 (
  echo FAILED. Read outputs\native-acceptance-latest.json.
  pause
  exit /b 1
)
echo PASS. Restart the manager using launch-compiled.cmd.
pause
exit /b 0
