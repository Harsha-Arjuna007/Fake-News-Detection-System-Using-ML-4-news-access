# Safely uninstalls OLD Python X.Y.Z installations (published by Python Software Foundation)
# while ALWAYS KEEPING the latest target version AND keeping Python Launcher intact.
# Runs ONLY after the latest Python version is confirmed installed and working.

param(
    [Parameter(Mandatory = $true)]
    [string]$KeepVersion
)

$keepClean = ($KeepVersion -replace '[^\d\.].*$', '').Trim()
try {
    $keepVerObj = [version]$keepClean
} catch {
    Write-Output "[WARN] Invalid KeepVersion '$KeepVersion'; skipping cleanup."
    exit 0
}

$roots = @(
    'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*',
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*'
)

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
$toRemove = New-Object System.Collections.Generic.List[object]
$seenKeys = @{}

foreach ($r in $roots) {
    Get-ItemProperty $r -ErrorAction SilentlyContinue | ForEach-Object {
        $name = [string]$_.DisplayName
        $pub  = [string]$_.Publisher
        if (-not $name -or $pub -notmatch 'Python Software Foundation') { return }
        # Never touch Python Launcher or non-core packages
        if ($name -imatch 'Launcher|Documentation|Test|Utility|Development|Standard Library|Executables|Core Interpreter|pip|Tcl|Tk') { return }
        if ($name -match '^Python\s+(\d+\.\d+\.\d+)\b') {
            $verStr = $Matches[1]
            try {
                $verObj = [version]$verStr
            } catch { return }
            if ($verObj -lt $keepVerObj) {
                $qUninst = [string]$_.QuietUninstallString
                $uninst  = [string]$_.UninstallString
                if (-not $qUninst -and -not $uninst) { return }
                $dedup = "$verStr|$name"
                if ($seenKeys.ContainsKey($dedup)) { return }
                $seenKeys[$dedup] = $true
                $toRemove.Add([PSCustomObject]@{
                    Name = $name
                    Version = $verStr
                    MajorMinor = "$($verObj.Major)$($verObj.Minor)"
                    QuietCmd = $qUninst
                    Cmd = $uninst
                })
            }
        }
    }
}

if ($toRemove.Count -eq 0) {
    Write-Output "[OK] No old Python versions found to remove (keeping Python $keepClean + Python Launcher)."
    exit 0
}

foreach ($item in $toRemove) {
    Write-Output "[INFO] Removing old $($item.Name) to save disk space..."
    $exePath = $null
    $argStr = $null

    $rawCmd = if ($item.QuietCmd) { $item.QuietCmd } else { $item.Cmd }
    if ($rawCmd -match '^"([^"]+)"\s*(.*)$') {
        $exePath = $Matches[1]
        $argStr = $Matches[2]
    } elseif ($rawCmd -match '^(\S+)\s*(.*)$') {
        $exePath = $Matches[1]
        $argStr = $Matches[2]
    }

    if (-not $exePath -or -not (Test-Path -LiteralPath $exePath)) {
        Write-Output "[WARN] Uninstaller executable not found for $($item.Name); skipping."
        continue
    }

    # Ensure silent/passive uninstall for official Python Burn bootstrapper
    if (-not $item.QuietCmd) {
        if ($argStr -notmatch '/uninstall') { $argStr = "$argStr /uninstall" }
        if ($argStr -notmatch '/quiet|/passive') { $argStr = "$argStr /passive" }
    } elseif ($argStr -notmatch '/quiet|/passive') {
        $argStr = "$argStr /passive"
    }

    try {
        if ($isAdmin) {
            $p = Start-Process -FilePath $exePath -ArgumentList $argStr.Trim() -Wait -PassThru
        } else {
            $p = Start-Process -FilePath $exePath -ArgumentList $argStr.Trim() -Verb RunAs -Wait -PassThru
        }
        if ($p -and $p.ExitCode -eq 0) {
            Write-Output "[OK] Removed old $($item.Name)."
            # Remove leftover empty directory if present (e.g. C:\Python313)
            $oldDir = "C:\Python$($item.MajorMinor)"
            if ((Test-Path -LiteralPath $oldDir) -and ((Get-ChildItem -LiteralPath $oldDir -Force -ErrorAction SilentlyContinue).Count -eq 0)) {
                Remove-Item -LiteralPath $oldDir -Force -ErrorAction SilentlyContinue
            }
            # Clean stale User PATH entries pointing to non-existent old Python directory
            $curPath = [Environment]::GetEnvironmentVariable('Path', 'User')
            if ($curPath) {
                $keepParts = $curPath -split ';' | Where-Object {
                    $_ -and -not ($_ -imatch "Python$($item.MajorMinor)(\\|$|Scripts)" -and -not (Test-Path -LiteralPath $_))
                }
                [Environment]::SetEnvironmentVariable('Path', ($keepParts -join ';'), 'User')
            }
        } else {
            $code = if ($p) { $p.ExitCode } else { 'unknown' }
            Write-Output "[WARN] Uninstaller for $($item.Name) exited with code $code."
        }
    } catch {
        Write-Output "[WARN] Could not uninstall $($item.Name): $($_.Exception.Message)"
    }
}

exit 0
