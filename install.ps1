<#
.SYNOPSIS
  One-click Windows installer for the Antigravity `school-exam-studio` skill.

.DESCRIPTION
  Clones or copies `school-exam-studio` into `%USERPROFILE%\.agents\skills\school-exam-studio`,
  installs Python dependencies, and verifies LibreOffice, Korean fonts, and Python modules.

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File install.ps1
  powershell -ExecutionPolicy Bypass -File install.ps1 -InstallLibreOffice
#>

param(
    [string]$TargetDir = (Join-Path $env:USERPROFILE ".agents\skills\school-exam-studio"),
    [string]$RepoUrl = "https://github.com/4ndrxxs/school-exam-studio.git",
    [switch]$InstallLibreOffice
)

$ErrorActionPreference = "Stop"

Write-Host "=== [school-exam-studio] Antigravity Skill Installer ===" -ForegroundColor Cyan

# 1. Ensure target directory exists and is populated
$scriptRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$isLocalRepo = Test-Path (Join-Path $scriptRoot "SKILL.md")

if ($isLocalRepo -and ([System.IO.Path]::GetFullPath($scriptRoot).TrimEnd('\') -eq [System.IO.Path]::GetFullPath($TargetDir).TrimEnd('\'))) {
    Write-Host "[1/4] Already located in Antigravity skills directory: $TargetDir" -ForegroundColor Green
} elseif ($isLocalRepo) {
    Write-Host "[1/4] Copying skill files to $TargetDir ..." -ForegroundColor Yellow
    New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
    Copy-Item -Path (Join-Path $scriptRoot "*") -Destination $TargetDir -Recurse -Force -Exclude "config.json", ".git", "__pycache__"
} else {
    Write-Host "[1/4] Cloning $RepoUrl into $TargetDir ..." -ForegroundColor Yellow
    if (Test-Path (Join-Path $TargetDir ".git")) {
        git -C $TargetDir pull --ff-only
    } else {
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $TargetDir) | Out-Null
        git clone $RepoUrl $TargetDir
    }
}

# 2. Check Python
Write-Host "[2/4] Checking Python..." -ForegroundColor Yellow
$pyCmd = Get-Command python -ErrorAction SilentlyContinue
if (-not $pyCmd) {
    throw "Python 3.10+ is required. Install Python from https://www.python.org/downloads/ (check 'Add Python to PATH') and re-run."
}
python --version

# 3. Install Python dependencies
Write-Host "[3/4] Installing Python dependencies from requirements.txt..." -ForegroundColor Yellow
$reqPath = Join-Path $TargetDir "requirements.txt"
python -m pip install --upgrade pip --quiet
python -m pip install -r $reqPath

# Optional LibreOffice installation for fast Visual PNG QA
$loPath = "C:\Program Files\LibreOffice\program\soffice.exe"
if (-not (Test-Path $loPath) -and -not (Get-Command soffice -ErrorAction SilentlyContinue)) {
    if ($InstallLibreOffice) {
        Write-Host "Installing LibreOffice via winget for Visual PNG QA..." -ForegroundColor Yellow
        winget install --id TheDocumentFoundation.LibreOffice -e --accept-source-agreements --accept-package-agreements
    } else {
        Write-Host "[Optional Tip] LibreOffice not found. For automatic Visual PNG QA, install LibreOffice:" -ForegroundColor DarkYellow
        Write-Host "  winget install --id TheDocumentFoundation.LibreOffice -e" -ForegroundColor Gray
    }
}

# 4. Run environment verification
Write-Host "[4/4] Running school-exam-studio environment check..." -ForegroundColor Yellow
python (Join-Path $TargetDir "scripts\setup_env.py") check

Write-Host ""
Write-Host "=== Installation Complete! ===" -ForegroundColor Green
Write-Host "Skill installed at: $TargetDir"
Write-Host "Restart or start a new Antigravity chat, then ask:" -ForegroundColor Cyan
Write-Host '  "school-exam-studio 초기 설정하고 학교 영어 기출 분석해줘"'
