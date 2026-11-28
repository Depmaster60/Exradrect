@echo off
setlocal
cd /d "%~dp0"
echo Verify native Canvas and SOCKS5 UDP WebRTC after rebuilding. No real profiles.
set "EXRADRECT_CHECK_FAILED=0"
python tools\verify_canvas_core.py --headed --register
if errorlevel 1 set "EXRADRECT_CHECK_FAILED=1"
python tools\verify_webrtc_core.py --headed --register
if errorlevel 1 set "EXRADRECT_CHECK_FAILED=1"
if "%EXRADRECT_CHECK_FAILED%"=="1" (
  echo FAILED. Read outputs\canvas-acceptance-latest.json and outputs\webrtc-acceptance-latest.json.
  pause
  exit /b 1
)
echo PASS within the reported native API and local proxy scope. Restart manager.
pause
exit /b 0
