@echo off
setlocal
cd /d "%~dp0"
if "%~1"=="" (
  python -m exradrect.proxy_quick
) else (
  python -m exradrect.proxy_quick "%~1"
)
set "EXRADRECT_CHECK_EXIT=%errorlevel%"
if not "%EXRADRECT_CHECK_EXIT%"=="0" pause
exit /b %EXRADRECT_CHECK_EXIT%
