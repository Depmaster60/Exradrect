@echo off
setlocal
cd /d "%~dp0"
echo Auditing six browser contexts in reference and configured temporary profiles.
echo No real profiles, proxy credentials or existing capability registrations are changed.
python tools\verify_contexts.py --headed
if errorlevel 1 (
  echo Audit incomplete or mismatches found. Read outputs\context-acceptance-latest.json.
  pause
  exit /b 1
)
echo PASS for observable values within the local audit scope.
echo Headers absent in both runs are reported separately, not verified as values.
echo External sites and proxy leaks are not covered.
pause
exit /b 0
