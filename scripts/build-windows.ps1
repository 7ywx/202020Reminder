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

    # PowerShell 对原生命令的非零退出码不会在所有版本中自动抛出异常，
    # 因此这里统一检查退出码，避免测试、检查或打包失败后脚本仍继续执行。
    Write-Host ">> $Command $($Arguments -join ' ')" -ForegroundColor Cyan
    & $Command @Arguments

    if ($LASTEXITCODE -ne 0) {
        throw "命令执行失败，退出码为 $LASTEXITCODE：$Command $($Arguments -join ' ')"
    }
}

$projectRoot = Split-Path -Parent $PSScriptRoot
$specPath = Join-Path $projectRoot "202020Reminder.spec"
$outputPath = Join-Path $projectRoot "dist\202020Reminder.exe"

if (-not (Get-Command "uv" -ErrorAction SilentlyContinue)) {
    throw "未找到 uv。请先安装 uv，并确认 uv 命令已加入 PATH 环境变量。"
}

if (-not (Test-Path -LiteralPath $specPath -PathType Leaf)) {
    throw "未找到 PyInstaller 配置文件：$specPath"
}

Push-Location $projectRoot

try {
    $syncArguments = @("sync", "--extra", "dev")

    if (-not $UpdateLock) {
        # 自动化构建默认要求 pyproject.toml 与 uv.lock 完全一致。
        # 这样可以避免某次构建临时解析出新版本依赖，却没有把实际依赖版本提交到仓库。
        $syncArguments += "--locked"
    }

    Invoke-CheckedCommand -Command "uv" -Arguments $syncArguments

    if ($RunChecks) {
        # 本地日常打包默认不强制运行检查，避免机器环境问题阻塞生成可执行文件；
        # GitHub Actions 会显式启用此参数，确保共享产物必须通过测试和静态检查。
        Invoke-CheckedCommand -Command "uv" -Arguments @("run", "pytest")
        Invoke-CheckedCommand -Command "uv" -Arguments @("run", "ruff", "check", ".")
    }

    # 不使用 PyInstaller 的 --clean 参数，因为它会清理缓存目录；
    # 当前项目保留增量构建目录可缩短本地打包时间，也避免脚本自动递归删除目录。
    Invoke-CheckedCommand -Command "uv" -Arguments @(
        "run",
        "python",
        "-m",
        "PyInstaller",
        "--noconfirm",
        "202020Reminder.spec"
    )

    if (-not (Test-Path -LiteralPath $outputPath -PathType Leaf)) {
        throw "PyInstaller 已结束，但没有找到预期产物：$outputPath"
    }

    $outputFile = Get-Item -LiteralPath $outputPath
    $outputSizeMb = [Math]::Round($outputFile.Length / 1MB, 2)

    Write-Host ""
    Write-Host "Windows 可执行文件构建成功。" -ForegroundColor Green
    Write-Host "产物：$outputPath"
    Write-Host "大小：$outputSizeMb MB"
}
finally {
    Pop-Location
}
