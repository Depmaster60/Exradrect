# Start the extracted release with a disposable store and close the Tk window.
$ErrorActionPreference = 'Stop'
$work = Join-Path ([IO.Path]::GetTempPath()) ('extrad-package-' + [guid]::NewGuid())
New-Item -ItemType Directory -Path $work | Out-Null
$proc = $null
try {
    Expand-Archive -LiteralPath "$PSScriptRoot/../dist/Extrad-Windows-x64.zip" -DestinationPath $work
    $exe = Join-Path $work 'Extrad/Extrad.exe'
    if (!(Test-Path -LiteralPath (Join-Path $work 'Extrad/licenses/Lucide.txt'))) { throw "Missing icon license" }
    $data = Join-Path $work 'test data'
    $proc = Start-Process -FilePath $exe -ArgumentList @('--data', ('"' + $data + '"')) -WindowStyle Hidden -PassThru
    $deadline = [datetime]::UtcNow.AddSeconds(40)
    do {
        Start-Sleep -Milliseconds 200
        $proc.Refresh()
        if ($proc.HasExited) { throw "Manager exited during startup ($($proc.ExitCode))" }
        $ready = $proc.MainWindowHandle -ne 0 -and $proc.MainWindowTitle -match 'Extrad' -and (Test-Path -LiteralPath "$data/metadata.sqlite")
    } until ($ready -or [datetime]::UtcNow -gt $deadline)
    if (!$ready) { throw "Packaged manager did not open its window and database." }
    if (!$proc.CloseMainWindow() -or !$proc.WaitForExit(15000) -or $proc.ExitCode -ne 0) { throw "Manager did not close cleanly." }
    Write-Output 'Packaged manager opened and closed successfully.'
} finally {
    if ($proc -and !$proc.HasExited) { $proc.Kill(); $proc.WaitForExit() }
    $resolved = (Resolve-Path -LiteralPath $work).Path
    if ((Split-Path -Parent $resolved) -eq ([IO.Path]::GetTempPath()).TrimEnd('\') -and (Split-Path -Leaf $resolved) -match '^extrad-package-[a-f0-9-]{36}$') {
        Remove-Item -LiteralPath $resolved -Recurse -Force
    }
}
