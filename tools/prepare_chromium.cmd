@echo off
setlocal
rem Run from the user's ordinary cmd/PowerShell. No admin elevation requested.
for %%I in ("%~dp0..\..\ExradrectBuild") do set "BUILD_ROOT=%%~fI"
set "GIT=git.exe"
set "DEPOT=%BUILD_ROOT%\depot_tools"
set "CHECKOUT=%BUILD_ROOT%\chromium"
set "DEPOT_TOOLS_WIN_TOOLCHAIN=0"
set /p CHROMIUM_REVISION=<"%~dp0chromium-revision.txt"
if "%~1"=="" goto usage
if /i "%~1"=="prepare" goto start
if /i "%~1"=="fetch" goto start
goto usage

:start
set "PREFLIGHT_SHELL=powershell.exe"
where.exe pwsh.exe >nul 2>nul
if not errorlevel 1 set "PREFLIGHT_SHELL=pwsh.exe"
"%PREFLIGHT_SHELL%" -NoProfile -File "%~dp0chromium_preflight.ps1" -BuildRoot "%BUILD_ROOT%"
if errorlevel 1 exit /b 1
if not exist "%BUILD_ROOT%" mkdir "%BUILD_ROOT%"
if errorlevel 1 exit /b 1
if exist "%DEPOT%" goto existing_depot
"%GIT%" clone https://chromium.googlesource.com/chromium/tools/depot_tools.git "%DEPOT%"
if errorlevel 1 exit /b 1
goto initialize

:existing_depot
if not exist "%DEPOT%\.git" (
  echo Existing depot_tools is not a Git checkout. Inspect it manually; nothing was replaced.
  exit /b 1
)
set "DEPOT_ORIGIN="
for /f "delims=" %%R in ('""%GIT%" -C "%DEPOT%" remote get-url origin"') do set "DEPOT_ORIGIN=%%R"
if not "%DEPOT_ORIGIN%"=="https://chromium.googlesource.com/chromium/tools/depot_tools.git" (
  echo Unexpected depot_tools origin. Inspect it manually; nothing was replaced.
  exit /b 1
)
set "DEPOT_DIRTY="
for /f "delims=" %%S in ('""%GIT%" -C "%DEPOT%" status --porcelain"') do set "DEPOT_DIRTY=1"
if defined DEPOT_DIRTY (
  echo Existing depot_tools has local changes. Inspect it manually; nothing was replaced.
  exit /b 1
)

:initialize
set "PATH=%DEPOT%;%PATH%"
rem First invocation is deliberately inside cmd.exe, as upstream requires.
call "%DEPOT%\gclient.bat" --version
if errorlevel 1 exit /b 1
"%GIT%" -C "%DEPOT%" rev-parse HEAD
if errorlevel 1 exit /b 1
if /i "%~1"=="prepare" exit /b 0
if exist "%CHECKOUT%" (
  echo Checkout directory already exists: %CHECKOUT%
  echo No checkout or reset performed. See docs\CHROMIUM-BUILD.md for resume instructions.
  exit /b 1
)
mkdir "%CHECKOUT%"
if errorlevel 1 exit /b 1
cd /d "%CHECKOUT%"
if errorlevel 1 exit /b 1
rem Configure Git only for this process and its children, not globally.
set "GIT_CONFIG_COUNT=4"
set "GIT_CONFIG_KEY_0=core.autocrlf"
set "GIT_CONFIG_VALUE_0=false"
set "GIT_CONFIG_KEY_1=core.filemode"
set "GIT_CONFIG_VALUE_1=false"
set "GIT_CONFIG_KEY_2=core.longpaths"
set "GIT_CONFIG_VALUE_2=true"
set "GIT_CONFIG_KEY_3=core.fscache"
set "GIT_CONFIG_VALUE_3=true"
call "%DEPOT%\fetch.bat" --nohooks --no-history chromium
if errorlevel 1 exit /b 1
"%GIT%" -C src fetch --depth 1 origin %CHROMIUM_REVISION%
if errorlevel 1 exit /b 1
"%GIT%" -C src checkout --detach %CHROMIUM_REVISION%
if errorlevel 1 exit /b 1
call "%DEPOT%\gclient.bat" sync --no-history --revision src@%CHROMIUM_REVISION%
if errorlevel 1 exit /b 1
set "ACTUAL_REVISION="
for /f "delims=" %%R in ('""%GIT%" -C src rev-parse HEAD"') do set "ACTUAL_REVISION=%%R"
if not "%ACTUAL_REVISION%"=="%CHROMIUM_REVISION%" (
  echo Revision verification failed.
  exit /b 1
)
echo Source sync completed: %ACTUAL_REVISION%
echo Compilation has NOT been performed. Read src\docs\windows_build_instructions.md before building.
exit /b 0

:usage
echo Usage: prepare_chromium.cmd prepare ^| fetch
echo prepare: check prerequisites, clone depot_tools if absent, initialize gclient.
echo fetch: also download Chromium and sync the revision in chromium-revision.txt.
exit /b 2
