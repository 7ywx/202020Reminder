[CmdletBinding()]
param(
    [string]$ExpectedBranch = "develop",
    [switch]$RunChecks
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
$buildScriptPath = Join-Path $PSScriptRoot "build-windows.ps1"

if (-not (Get-Command "git" -ErrorAction SilentlyContinue)) {
    throw "Git was not found. Install Git and ensure it is available on PATH."
}

if (-not (Test-Path -LiteralPath $buildScriptPath -PathType Leaf)) {
    throw "Local build script not found: $buildScriptPath"
}

Push-Location $projectRoot

try {
    $currentBranch = (& git branch --show-current).Trim()

    if ($LASTEXITCODE -ne 0) {
        throw "Could not read the current Git branch."
    }

    if ([string]::IsNullOrWhiteSpace($currentBranch)) {
        throw "The repository is in detached HEAD state; automatic pull was stopped."
    }

    if ($currentBranch -ne $ExpectedBranch) {
        throw "Current branch is '$currentBranch'; expected '$ExpectedBranch'. Switch branches and retry."
    }

    $workingTreeStatus = & git status --porcelain

    if ($LASTEXITCODE -ne 0) {
        throw "Could not inspect the Git working tree."
    }

    if ($workingTreeStatus) {
        throw "The working tree has uncommitted changes. Commit or handle them before updating."
    }

    Invoke-CheckedCommand -Command "git" -Arguments @("pull", "--ff-only")

    $buildArguments = @{}

    if ($RunChecks) {
        $buildArguments["RunChecks"] = $true
    }

    & $buildScriptPath @buildArguments
}
finally {
    Pop-Location
}
