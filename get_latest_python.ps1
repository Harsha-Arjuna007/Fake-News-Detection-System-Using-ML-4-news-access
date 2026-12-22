# Queries official python.org dynamically to find the latest STABLE Python release
# that has a real Windows binary installer (.exe) for this PC's architecture.
# Ignores alpha/beta/rc pre-releases. Falls back to 3.15.3 if parsing fails.
#
# Output format:
#   OK|<version>|<installer_url>|<target_dir>

param(
    [string]$Arch = "amd64"
)

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

if ($Arch -eq "arm64") {
    $suffix = "arm64"
} else {
    $suffix = "amd64"
}

$fallbackVer = "3.15.3"
$latestVer = $null

function Test-InstallerUrl([string]$ver, [string]$archSuffix) {
    $url = "https://www.python.org/ftp/python/$ver/python-$ver-$archSuffix.exe"
    try {
        $req = Invoke-WebRequest -Uri $url -Method Head -TimeoutSec 8 -UseBasicParsing
        if ($req.StatusCode -ge 200 -and $req.StatusCode -lt 400) {
            return $url
        }
    } catch {
        return $null
    }
    return $null
}

# Primary: Parse official Python.org Windows downloads page for stable X.Y.Z installers
try {
    $page = (Invoke-WebRequest -Uri "https://www.python.org/downloads/windows/" -TimeoutSec 12 -UseBasicParsing).Content
    $matches = [regex]::Matches($page, 'https://www\.python\.org/ftp/python/(\d+\.\d+\.\d+)/python-\1-' + $suffix + '\.exe')
    $versions = New-Object System.Collections.Generic.List[version]
    $seen = @{}
    foreach ($m in $matches) {
        $vStr = $m.Groups[1].Value
        if (-not $seen.ContainsKey($vStr)) {
            $seen[$vStr] = $true
            try {
                $v = [version]$vStr
                # Skip very old releases
                if ($v.Major -ge 3 -and $v.Minor -ge 10) {
                    $versions.Add($v)
                }
            } catch {}
        }
    }
    if ($versions.Count -gt 0) {
        $sorted = $versions | Sort-Object -Descending
        foreach ($cand in ($sorted | Select-Object -First 4)) {
            $u = Test-InstallerUrl $cand.ToString() $suffix
            if ($u) {
                $latestVer = $cand
                $installerUrl = $u
                break
            }
        }
    }
} catch {}

# Fallback: Check official FTP directory index for highest stable 3.x.y folder with installer
if (-not $latestVer) {
    try {
        $ftpHtml = (Invoke-WebRequest -Uri "https://www.python.org/ftp/python/" -TimeoutSec 12 -UseBasicParsing).Content
        $dirMatches = [regex]::Matches($ftpHtml, 'href="(\d+\.\d+\.\d+)/"')
        $versions = New-Object System.Collections.Generic.List[version]
        $seen = @{}
        foreach ($m in $dirMatches) {
            $vStr = $m.Groups[1].Value
            if (-not $seen.ContainsKey($vStr)) {
                $seen[$vStr] = $true
                try {
                    $v = [version]$vStr
                    if ($v.Major -eq 3 -and $v.Minor -ge 13) {
                        $versions.Add($v)
                    }
                } catch {}
            }
        }
        $sorted = $versions | Sort-Object -Descending
        foreach ($cand in ($sorted | Select-Object -First 6)) {
            $u = Test-InstallerUrl $cand.ToString() $suffix
            if ($u) {
                $latestVer = $cand
                $installerUrl = $u
                break
            }
        }
    } catch {}
}

# Final safe fallback if HTML format changes
if (-not $latestVer) {
    $latestVer = [version]$fallbackVer
    $installerUrl = "https://www.python.org/ftp/python/$fallbackVer/python-$fallbackVer-$suffix.exe"
}

$dirTag = "Python$($latestVer.Major)$($latestVer.Minor)"
if ($suffix -eq "arm64") {
    $targetDir = "C:\$dirTag-arm64"
} else {
    $targetDir = "C:\$dirTag"
}

Write-Output ("OK|" + $latestVer.ToString() + "|" + $installerUrl + "|" + $targetDir)
exit 0
