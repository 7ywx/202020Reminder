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

    # git 属于原生命令，需要显式检查退出码，否则网络错误、认证失败等情况
    # 可能只打印错误信息，但脚本仍错误地进入后续打包步骤。
    Write-Host ">> $Command $($Arguments -join ' ')" -ForegroundColor Cyan
    & $Command @Arguments

    if ($LASTEXITCODE -ne 0) {
        throw "命令执行失败，退出码为 $LASTEXITCODE：$Command $($Arguments -join ' ')"
    }
}

$projectRoot = Split-Path -Parent $PSScriptRoot
$buildScriptPath = Join-Path $PSScriptRoot "build-windows.ps1"

if (-not (Get-Command "git" -ErrorAction SilentlyContinue)) {
    throw "未找到 Git。请先安装 Git，并确认 git 命令已加入 PATH 环境变量。"
}

if (-not (Test-Path -LiteralPath $buildScriptPath -PathType Leaf)) {
    throw "未找到本地构建脚本：$buildScriptPath"
}

Push-Location $projectRoot

try {
    $currentBranch = (& git branch --show-current).Trim()

    if ($LASTEXITCODE -ne 0) {
        throw "无法读取当前 Git 分支。"
    }

    if ([string]::IsNullOrWhiteSpace($currentBranch)) {
        throw "当前仓库处于 detached HEAD 状态，无法安全地自动拉取代码。"
    }

    if ($currentBranch -ne $ExpectedBranch) {
        # 自动拉取前强制检查分支，避免用户在功能分支上运行脚本时，
        # 错误地把其他分支更新混入当前工作内容。
        throw "当前分支为 '$currentBranch'，预期分支为 '$ExpectedBranch'。请切换分支后重试。"
    }

    $workingTreeStatus = & git status --porcelain

    if ($LASTEXITCODE -ne 0) {
        throw "无法检查 Git 工作区状态。"
    }

    if ($workingTreeStatus) {
        # 不自动 stash、reset 或覆盖用户文件。脏工作区可能导致拉取冲突，
        # 因此要求用户先明确提交或处理修改，再执行自动更新。
        throw "当前工作区存在未提交修改。请先提交或手动处理这些修改，再执行自动拉取和打包。"
    }

    # --ff-only 只接受快进更新，分支发生分叉时直接停止，
    # 从而避免自动脚本生成未经确认的合并提交。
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
