[CmdletBinding()]
param(
    [switch]$RunChecks,
    [switch]$UpdateLock
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

function Invoke-CheckedCommand {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Command,

        [Parameter(Mandatory = $true)]
        [string[]]$Arguments
    )

    Write-Host ">> $Command $($Arguments -join ' ')" -ForegroundColor Cyan
    & $Command @Arguments

    if ($LASTEXITCODE -ne 0) {
        throw "Command failed with exit code $LASTEXITCODE`: $Command $($Arguments -join ' ')"
    }
}

$projectRoot = Split-Path -Parent $PSScriptRoot
$specPath = Join-Path $projectRoot "202020Reminder.spec"
$outputDir = Join-Path $projectRoot "dist\202020Reminder"
$outputPath = Join-Path $outputDir "202020Reminder.exe"

$uvCommand = Get-Command "uv" -ErrorAction SilentlyContinue

if ($null -eq $uvCommand) {
    $localUv = Join-Path $env:USERPROFILE ".local\bin\uv.exe"
    if (Test-Path -LiteralPath $localUv -PathType Leaf) {
        $uvCommand = [PSCustomObject]@{ Source = $localUv }
    }
    else {
        throw "uv was not found. Install uv and ensure it is available on PATH."
    }
}

if (-not (Test-Path -LiteralPath $specPath -PathType Leaf)) {
    throw "PyInstaller specification not found: $specPath"
}

Push-Location $projectRoot

try {
    $syncArguments = @("sync", "--extra", "dev")

    if (-not $UpdateLock) {
        $syncArguments += "--locked"
    }

    Invoke-CheckedCommand -Command $uvCommand.Source -Arguments $syncArguments

    if ($RunChecks) {
        $pytestTemp = Join-Path $projectRoot "build\pytest-$PID"
        Invoke-CheckedCommand -Command $uvCommand.Source -Arguments @(
            "run",
            "pytest",
            "--basetemp",
            $pytestTemp,
            "-p",
            "no:cacheprovider"
        )
        Invoke-CheckedCommand -Command $uvCommand.Source -Arguments @("run", "ruff", "check", ".")
    }

    Invoke-CheckedCommand -Command $uvCommand.Source -Arguments @(
        "run",
        "python",
        "-m",
        "PyInstaller",
        "--noconfirm",
        "202020Reminder.spec"
    )

    if (-not (Test-Path -LiteralPath $outputPath -PathType Leaf)) {
        throw "PyInstaller finished without producing the expected file: $outputPath"
    }

    $outputSizeBytes = (
        Get-ChildItem -LiteralPath $outputDir -Recurse -File |
            Measure-Object -Property Length -Sum
    ).Sum
    $outputSizeMb = [Math]::Round($outputSizeBytes / 1MB, 2)

    Write-Host ""
    Write-Host "Windows executable built successfully." -ForegroundColor Green
    Write-Host "Output directory: $outputDir"
    Write-Host "Launcher: $outputPath"
    Write-Host "Directory size: $outputSizeMb MB"
}
finally {
    Pop-Location
}
