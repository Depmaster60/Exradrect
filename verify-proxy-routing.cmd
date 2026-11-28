@echo off
setlocal
cd /d "%~dp0"
echo Testing real Chromium through local authenticated HTTP and SOCKS5 fixtures.
echo No user profiles, external proxy credentials or capability registrations are used.
python -m tests.auth_browser_checks
if errorlevel 1 (
  echo FAILED. Read outputs\proxy-routing-latest.json.
  pause
  exit /b 1
)
echo PASS within local proxy-routing scope. External proxy leaks are not covered.
pause
exit /b 0
