@echo off
setlocal
cd /d "%~dp0"
echo Verifying native CPU and Windows identity in temporary profiles. No rebuild.
echo Existing profiles and proxy credentials are not used.
python tools\verify_identity_core.py --headed --register
if errorlevel 1 (
  echo FAILED. Read outputs\identity-acceptance-latest.json.
  pause
  exit /b 1
)
echo PASS. Restart the manager using launch-compiled.cmd.
pause
exit /b 0
