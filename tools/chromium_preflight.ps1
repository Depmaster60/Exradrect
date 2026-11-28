param([string]$BuildRoot = (Join-Path $PSScriptRoot '..\..\ExradrectBuild'))

# Read-only checks. No installation, registry edits or global PATH changes.
$ErrorActionPreference = 'Stop'
$failed = $false
function Report([string]$Name, [bool]$Ok, [string]$Detail) {
    if ($Ok) { Write-Output "[OK] $Name : $Detail" }
    else { Write-Output "[MISSING] $Name : $Detail"; $script:failed = $true }
}

$root = [IO.Path]::GetFullPath($BuildRoot)
Write-Output "[INFO] Build path (quote as one argument): $root"
Report 'Windows x64' (($env:PROCESSOR_ARCHITECTURE -eq 'AMD64' -or $env:PROCESSOR_ARCHITEW6432 -eq 'AMD64') -and $env:OS -eq 'Windows_NT') ([Environment]::OSVersion.VersionString)
$revision = (Get-Content -LiteralPath (Join-Path $PSScriptRoot 'chromium-revision.txt') -Raw).Trim()
Report 'Pinned revision' ($revision -cmatch '^[0-9a-f]{40}$') $revision
$git = (Get-Command git.exe -ErrorAction SilentlyContinue).Source
if ($git) {
    $version = & $git --version
    Report 'Git' ($LASTEXITCODE -eq 0) "$git; $version"
} else { Report 'Git' $false $git }

$drive = Get-PSDrive -Name ([IO.Path]::GetPathRoot($root).Substring(0,1))
Report 'Disk space' ($drive.Free -ge 100GB) ('{0:N1} GiB free; initial checkout minimum 100 GiB, build needs more' -f ($drive.Free / 1GB))
try {
    $volume = [IO.DriveInfo]::new([IO.Path]::GetPathRoot($root))
    Report 'NTFS' ($volume.DriveFormat -eq 'NTFS') $volume.DriveFormat
} catch { Report 'NTFS' $false ('Could not inspect filesystem: ' + $_.Exception.Message) }

$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
if (Test-Path -LiteralPath $vswhere) {
    $json = & $vswhere -latest -prerelease -products '*' -version '[18.0,19.0)' -requires Microsoft.VisualStudio.Workload.NativeDesktop Microsoft.VisualStudio.Component.VC.Tools.x86.x64 Microsoft.VisualStudio.Component.VC.ATLMFC -format json
    if ($LASTEXITCODE -ne 0) { throw 'vswhere failed' }
    $installations = @($json | ConvertFrom-Json)
    $valid = @($installations | Where-Object { $_.isComplete -and $_.isLaunchable })
    Report 'Visual Studio 2026 C++ / ATL / MFC' ($valid.Count -gt 0) (($valid | ForEach-Object { $_.installationPath + ' ' + $_.installationVersion }) -join '; ')
} else { Report 'Visual Studio Installer' $false $vswhere }

$sdk = '10.0.28000.0'
$sdkFiles = @("Include\$sdk\um\Windows.h", "Include\$sdk\ucrt\stdio.h", "Lib\$sdk\um\x64\kernel32.lib", "Lib\$sdk\ucrt\x64\ucrt.lib", "bin\$sdk\x64\rc.exe")
$candidates = @()
foreach ($key in @('HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows Kits\Installed Roots', 'HKLM:\SOFTWARE\Microsoft\Windows Kits\Installed Roots')) {
    try {
        $registered = (Get-ItemProperty -LiteralPath $key -Name KitsRoot10).KitsRoot10
        if ($registered) { $candidates += $registered }
    } catch { }
}
$candidates += Join-Path ${env:ProgramFiles(x86)} 'Windows Kits\10'
$candidates += Join-Path $env:ProgramFiles 'Windows Kits\10'
$candidates = @($candidates | Select-Object -Unique)
$kits = $candidates[0]
foreach ($candidate in $candidates) {
    $absent = @($sdkFiles | Where-Object { -not (Test-Path -LiteralPath (Join-Path $candidate $_)) })
    if ($absent.Count -eq 0) { $kits = $candidate; break }
}
$missing = @($sdkFiles | Where-Object { -not (Test-Path -LiteralPath (Join-Path $kits $_)) })
Report 'SDK 28000 files' ($missing.Count -eq 0) "$kits; install SDK package 10.0.28000.2270; directory name alone does not verify package patch version"
$debugger = Join-Path $kits 'Debuggers\x64\dbghelp.dll'
if (Test-Path -LiteralPath $debugger) {
    $info = (Get-Item -LiteralPath $debugger).VersionInfo
    $version = [version]::new($info.FileMajorPart, $info.FileMinorPart, $info.FileBuildPart, $info.FilePrivatePart)
    Report 'SDK Debugging Tools' ($version -ge [version]'10.0.26100.3323') ([string]$version)
} else { Report 'SDK Debugging Tools' $false $debugger }

$depot = Join-Path $root 'depot_tools'
if (Test-Path -LiteralPath $depot) {
    Write-Output "[INFO] Existing depot_tools: $depot (preparation script validates it before use)"
} else { Write-Output "[INFO] depot_tools not downloaded: $depot" }
Write-Output '[INFO] This check does not prove network access, sufficient RAM or successful compilation.'
if ($failed) { exit 1 }
exit 0
