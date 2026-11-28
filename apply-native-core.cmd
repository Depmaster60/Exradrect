@echo off
setlocal
cd /d "%~dp0"
if not exist "%~dp0.browser-tmp" mkdir "%~dp0.browser-tmp"
if errorlevel 1 goto failed
set "TEMP=%~dp0.browser-tmp"
set "TMP=%~dp0.browser-tmp"
echo Close all compiled Chromium windows before continuing.
echo This installs 24 checked source files, rebuilds chrome and tests native APIs.
echo Existing profile data is not used by the tests.
pause
python tools\rust_depfile_patch.py
if errorlevel 1 goto failed
python tools\protoc_launcher_patch.py
if errorlevel 1 goto failed
python tools\midl_temp_patch.py
if errorlevel 1 goto failed
python tools\inspector_depfile_patch.py
if errorlevel 1 goto failed
python tools\native_persona_patch.py --apply
if errorlevel 1 goto failed
for %%I in ("%~dp0..\ExradrectBuild") do set "BUILD_ROOT=%%~fI"
set "PATH=%BUILD_ROOT%\depot_tools;%PATH%"
set "DEPOT_TOOLS_WIN_TOOLCHAIN=0"
if not defined vs2026_install if exist "D:\Visual Studio\VC" set "vs2026_install=D:\Visual Studio"
if not defined WINDOWSSDKDIR if exist "D:\Windows Kits\10\Include\10.0.28000.0\um\Windows.h" set "WINDOWSSDKDIR=D:\Windows Kits\10"
if not defined WINDOWSSDKDIR if exist "D:\Programs\Include\10.0.28000.0\um\Windows.h" set "WINDOWSSDKDIR=D:\Programs"
pushd "%BUILD_ROOT%\chromium\src"
if errorlevel 1 goto failed
python "%BUILD_ROOT%\depot_tools\autoninja.py" -C out\Exradrect chrome
if errorlevel 1 (
  popd
  goto failed
)
popd
set "EXRADRECT_CHECK_FAILED=0"
python tools\verify_native_core.py --headed --register
if errorlevel 1 set "EXRADRECT_CHECK_FAILED=1"
python tools\verify_privacy_core.py --headed --register
if errorlevel 1 set "EXRADRECT_CHECK_FAILED=1"
python tools\verify_identity_core.py --headed --register
if errorlevel 1 set "EXRADRECT_CHECK_FAILED=1"
python tools\verify_canvas_core.py --headed --register
if errorlevel 1 set "EXRADRECT_CHECK_FAILED=1"
python tools\verify_webrtc_core.py --headed --register
if errorlevel 1 set "EXRADRECT_CHECK_FAILED=1"
python tools\verify_webrtc_modes.py --register
if errorlevel 1 set "EXRADRECT_CHECK_FAILED=1"
if "%EXRADRECT_CHECK_FAILED%"=="1" goto failed
echo PASS. Restart the manager using launch-compiled.cmd.
pause
exit /b 0
:failed
echo FAILED. Only individually verified capabilities can be activated.
echo Read outputs\native-acceptance-latest.json and outputs\privacy-acceptance-latest.json.
echo Read outputs\identity-acceptance-latest.json for CPU and Client Hints acceptance.
echo Read outputs\canvas-acceptance-latest.json and outputs\webrtc-acceptance-latest.json.
echo Keep this console open and review the first error above.
pause
exit /b 1
