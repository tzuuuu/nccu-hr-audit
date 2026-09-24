[CmdletBinding()]
param(
    [switch]$SkipInstall,
    [switch]$SkipTests
)

$ErrorActionPreference = "Stop"

$ProjectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$VenvPython = Join-Path $ProjectRoot ".venv\Scripts\python.exe"
$BuildDirectory = Join-Path $ProjectRoot "build"
$DistDirectory = Join-Path $ProjectRoot "dist"
$ApplicationName = "政大人事資料檢核工具"

Set-Location $ProjectRoot

function Invoke-Checked {
    param(
        [Parameter(Mandatory = $true)]
        [string]$FilePath,
        [Parameter(Mandatory = $false)]
        [string[]]$ArgumentList = @()
    )

    & $FilePath @ArgumentList
    if ($LASTEXITCODE -ne 0) {
        throw "命令執行失敗（$LASTEXITCODE）：$FilePath $($ArgumentList -join ' ')"
    }
}

if (-not (Test-Path $VenvPython)) {
    Write-Host "建立專案 virtual environment..."
    Invoke-Checked -FilePath "py" -ArgumentList @("-3.12", "-m", "venv", ".venv")
}

if (-not $SkipInstall) {
    Write-Host "安裝鎖定的執行與建置依賴..."
    Invoke-Checked -FilePath $VenvPython -ArgumentList @("-m", "pip", "install", "--upgrade", "pip")
    Invoke-Checked -FilePath $VenvPython -ArgumentList @("-m", "pip", "install", "-r", "requirements-build.txt")
}

if (-not $SkipTests) {
    Write-Host "執行自動化測試..."
    Invoke-Checked -FilePath $VenvPython -ArgumentList @("-m", "unittest", "discover", "-s", "tests", "-q")
}

Write-Host "清理舊的 PyInstaller 建置產物..."
if (Test-Path $BuildDirectory) {
    Remove-Item -Recurse -Force $BuildDirectory
}
if (Test-Path $DistDirectory) {
    Remove-Item -Recurse -Force $DistDirectory
}

Write-Host "建立 Windows onedir 應用程式..."
$pyInstallerArguments = @(
    "-m", "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onedir",
    "--windowed",
    "--name", $ApplicationName,
    "--collect-submodules", "rules",
    "app\main.py"
)
Invoke-Checked -FilePath $VenvPython -ArgumentList $pyInstallerArguments

$BundleRoot = Join-Path $DistDirectory $ApplicationName
$BundleDataDirectory = Join-Path $BundleRoot "data"
$BundleRulesDirectory = Join-Path $BundleRoot "rules"

Write-Host "放置可維護的外部設定檔..."
New-Item -ItemType Directory -Force -Path $BundleDataDirectory | Out-Null
New-Item -ItemType Directory -Force -Path $BundleRulesDirectory | Out-Null
Copy-Item (Join-Path $ProjectRoot "data\source_registry.yaml") $BundleDataDirectory
Copy-Item (Join-Path $ProjectRoot "data\health_insurance_identity_map.yaml") $BundleDataDirectory
Copy-Item (Join-Path $ProjectRoot "rules\registry.yaml") $BundleRulesDirectory

Write-Host ""
Write-Host "Windows onedir 建置完成："
Write-Host $BundleRoot
Write-Host "請將整個資料夾複製到 Windows 測試機，不要只複製 .exe。"
