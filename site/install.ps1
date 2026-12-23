<#
.SYNOPSIS
Zero-clone remote installer for BiasAperture (Windows PowerShell).

.DESCRIPTION
Bootstraps uv if missing and installs BiasAperture globally via `uv tool install`
from the GitHub HTTPS archive (no git or pre-installed Python required).
Supports both `irm <url>/install.ps1 | iex` (configured via env vars) and
direct invocation with `-Mode core|direct -Ref <branch-or-tag>`.
With no mode given, an existing Direct Model install stays Direct Model.
#>
param(
    [ValidateSet("core", "direct")]
    [string]$Mode = $(if ($env:BIAS_APERTURE_MODE) { $env:BIAS_APERTURE_MODE.ToLowerInvariant() } else { "core" }),
    [string]$Ref = $(if ($env:BIAS_APERTURE_REF) { $env:BIAS_APERTURE_REF } else { "main" })
)

$ErrorActionPreference = "Stop"
$ModeChosen = $PSBoundParameters.ContainsKey("Mode") -or [bool]$env:BIAS_APERTURE_MODE
# ValidateSet does not check a default taken from the environment under -File.
if ($Mode -notin "core", "direct") { throw "Invalid mode '$Mode'. Expected 'core' or 'direct'." }

# Public mirror: the installer does not sign in, so a private repository returns 404.
$RepoUrl = "https://github.com/AaradhyaDT/BiasAperture"
if ($Ref -match "^refs/") {
    $ArchiveUrl = "$RepoUrl/archive/$Ref.zip"
} else {
    $HeadUrl = "$RepoUrl/archive/refs/heads/$Ref.zip"
    $TagUrl = "$RepoUrl/archive/refs/tags/$Ref.zip"
    try {
        Invoke-WebRequest -Uri $HeadUrl -Method Head -UseBasicParsing -ErrorAction Stop | Out-Null
        $ArchiveUrl = $HeadUrl
    } catch {
        try {
            Invoke-WebRequest -Uri $TagUrl -Method Head -UseBasicParsing -ErrorAction Stop | Out-Null
            $ArchiveUrl = $TagUrl
        } catch {
            throw "Could not download branch or tag '$Ref' from $RepoUrl. Check the name and your internet connection."
        }
    }
}

Write-Host "==================================================================" -ForegroundColor Cyan
Write-Host " BiasAperture Remote Installer (Windows) - Mode: $Mode (Ref: $Ref)" -ForegroundColor Cyan
Write-Host "==================================================================" -ForegroundColor Cyan

function Add-UvUserPaths {
    $homeDir = if ($env:USERPROFILE) { $env:USERPROFILE } elseif ($env:HOME) { $env:HOME } else { $HOME }
    if (-not $homeDir) {
        return
    }
    $pathSep = [string][System.IO.Path]::PathSeparator
    $candidates = @(
        (Join-Path (Join-Path $homeDir ".local") "bin"),
        (Join-Path (Join-Path $homeDir ".cargo") "bin")
    )
    foreach ($dir in $candidates) {
        $currentEntries = if ($env:PATH) { $env:PATH.Split($pathSep) } else { @() }
        if ((Test-Path $dir) -and (-not ($currentEntries -contains $dir))) {
            $env:PATH = if ($env:PATH) { "$dir$pathSep$env:PATH" } else { $dir }
        }
    }
}

Add-UvUserPaths

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "[*] uv not found. Installing Astral uv..." -ForegroundColor Yellow
    Invoke-RestMethod "https://astral.sh/uv/install.ps1" | Invoke-Expression
    Add-UvUserPaths
    if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
        throw "uv installation succeeded, but 'uv' is not on PATH. Restart PowerShell and re-run."
    }
} else {
    Write-Host "[*] Found uv: $((Get-Command uv).Source)" -ForegroundColor Green
}

# uv replaces the whole tool environment, so carry an existing install's extras forward.
# shortcut: reads uv's receipt, not a public API; if its format changes we fall back to core.
if (-not $ModeChosen) {
    # A coloured or wrongly decoded path (FORCE_COLOR, non-ASCII user name) misses the receipt.
    $prevEncoding = [Console]::OutputEncoding
    try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
    $toolDir = & uv tool dir --color never
    try { [Console]::OutputEncoding = $prevEncoding } catch {}
    if ($toolDir) {
        $receipt = Join-Path (Join-Path "$toolDir" "bias-aperture") "uv-receipt.toml"
        $pattern = 'name = "bias-aperture", extras = \[[^\]]*"(all|direct)"'
        if ((Test-Path -LiteralPath $receipt) -and (Select-String -LiteralPath $receipt -Pattern $pattern -Quiet)) {
            $Mode = "direct"
            Write-Host "[*] Keeping the Direct Model extras you already have. To remove them, set `$env:BIAS_APERTURE_MODE='core' and re-run." -ForegroundColor Yellow
        }
    }
}

function Invoke-BiasApertureToolInstall {
    param([string]$Extras)
    $spec = "bias_aperture[$Extras] @ $ArchiveUrl"
    Write-Host "[*] Installing $spec ..." -ForegroundColor Cyan
    & uv tool install --force --python ">=3.11" $spec | Out-Host
    return $LASTEXITCODE
}

if ($Mode -eq "direct") {
    $code = Invoke-BiasApertureToolInstall -Extras "all"
    if ($code -ne 0) {
        throw "BiasAperture direct installation (bias_aperture[all]) failed with exit code $code. Retry with -Mode core for CSV-only installation."
    }
} else {
    $code = Invoke-BiasApertureToolInstall -Extras "fairness"
    if ($code -ne 0) {
        throw "BiasAperture installation failed with exit code $code."
    }
}

Write-Host "[*] Updating shell PATH configuration via 'uv tool update-shell'..." -ForegroundColor Cyan
& uv tool update-shell | Out-Null
Add-UvUserPaths

Write-Host "[*] Verifying bias-aperture CLI..." -ForegroundColor Cyan
& bias-aperture --help | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "bias-aperture CLI verification failed. Ensure %USERPROFILE%\.local\bin is in PATH."
}

Write-Host ""
Write-Host "[OK] BiasAperture installed cleanly." -ForegroundColor Green
Write-Host "     Launch Audit Studio:  bias-aperture ui"
Write-Host "     Run CLI audit:        bias-aperture --help"
