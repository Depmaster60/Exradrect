@echo off
setlocal
for %%I in ("%~dp0..\ExradrectBuild\chromium\src\out\Exradrect\chrome.exe") do set "EXRADRECT_COMPILED_CORE=%%~fI"
if not exist "%EXRADRECT_COMPILED_CORE%" (
  echo Compiled Chromium was not found:
  echo %EXRADRECT_COMPILED_CORE%
  pause
  exit /b 1
)
call "%~dp0launch.cmd" --browser "%EXRADRECT_COMPILED_CORE%" %*
exit /b %errorlevel%
