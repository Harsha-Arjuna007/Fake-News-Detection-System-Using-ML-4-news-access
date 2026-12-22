# Discovers the HIGHEST installed Python 3.10+ executable on Windows 10/11.
# Explicitly ignores the Microsoft Store WindowsApps stub.
# Output format:
#   OK|<version>|<full_path_to_python.exe>
#   OLD|<version (path)>|

$cands = New-Object System.Collections.Generic.List[string]

# Scan C:\Python3*, Program Files, and LocalAppData dynamically (future-proof for 3.15, 3.16, ...)
foreach ($root in @('C:\', $env:ProgramFiles, (Join-Path $env:LOCALAPPDATA 'Programs\Python'))) {
    if ($root -and (Test-Path -LiteralPath $root)) {
        Get-ChildItem -LiteralPath $root -Directory -Filter 'Python3*' -ErrorAction SilentlyContinue | ForEach-Object {
            $exe = Join-Path $_.FullName 'python.exe'
            if (Test-Path -LiteralPath $exe) {
                $cands.Add($exe)
            }
        }
    }
}

foreach ($rk in @('HKCU:\Software\Python\PythonCore', 'HKLM:\Software\Python\PythonCore')) {
    Get-ChildItem $rk -ErrorAction SilentlyContinue | ForEach-Object {
        $ip = Get-ItemProperty ($_.PSPath + '\InstallPath') -ErrorAction SilentlyContinue
        if ($ip -and $ip.ExecutablePath) {
            $cands.Add([string]$ip.ExecutablePath)
        }
    }
}

foreach ($cmdName in @('python.exe', 'python3.exe')) {
    Get-Command $cmdName -All -ErrorAction SilentlyContinue | ForEach-Object {
        $cands.Add([string]$_.Source)
    }
}

$seen = @{}
$valid = New-Object System.Collections.Generic.List[object]
$old = $null

foreach ($c in $cands) {
    if (-not $c) { continue }
    if ($c -imatch 'WindowsApps') { continue }
    $k = $c.ToLowerInvariant()
    if ($seen.ContainsKey($k)) { continue }
    $seen[$k] = $true
    if (-not (Test-Path -LiteralPath $c)) { continue }
    try {
        $verOut = & $c -c "import sys; print(sys.version.split()[0])" 2>$null
        if ($LASTEXITCODE -ne 0 -or -not $verOut) { continue }
        $vStr = ($verOut | Select-Object -First 1).ToString().Trim()
        # Only accept pure numeric stable version prefix (e.g., 3.15.3)
        $clean = ($vStr -replace '[^\d\.].*$', '')
        $vObj = [version]$clean
        if ($vObj.Major -eq 3 -and $vObj.Minor -ge 10) {
            $valid.Add([PSCustomObject]@{ Ver = $vObj; Str = $vStr; Path = $c })
        } elseif (-not $old) {
            $old = ($vStr + " (" + $c + ")")
        }
    } catch {
        continue
    }
}

if ($valid.Count -gt 0) {
    # Always return the HIGHEST installed compatible Python version!
    $best = $valid | Sort-Object -Property Ver -Descending | Select-Object -First 1
    Write-Output ("OK|" + $best.Str + "|" + $best.Path)
    exit 0
}

if ($old) {
    Write-Output ("OLD|" + $old + "|")
}
exit 0
