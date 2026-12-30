# 백엔드를 PyInstaller 로 묶는다 → backend\dist\jeju-backend\jeju-backend.exe  (Windows 빌드 PC)
#   powershell -ExecutionPolicy Bypass -File scripts\build_backend.ps1
#   -Python   빌드에 쓸 파이썬 (기본 py -3.11)
param([string]$Python = "")
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Backend = Join-Path $Root "backend"
$Venv = Join-Path $Backend ".venv-build"
$Py = Join-Path $Venv "Scripts\python.exe"

if (-not (Test-Path $Py)) {
    if ($Python) { & $Python -m venv $Venv } else { & py -3.11 -m venv $Venv }
    if ($LASTEXITCODE -ne 0) { throw "파이썬 3.11 가상환경을 만들지 못했습니다 (python.org 에서 3.11 설치 후 다시)." }
    & $Py -m pip install -q --upgrade pip
}
& $Py -m pip install -q -r (Join-Path $Backend "requirements.txt") -r (Join-Path $Backend "requirements-build.txt")
if ($LASTEXITCODE -ne 0) { throw "패키지 설치 실패" }

Push-Location $Backend
try {
    # .env 는 읽지도 묶지도 않는다 (빌드 중 툴 패키지를 훑을 때 키가 섞이지 않게 없는 파일을 가리킨다)
    $env:JEJU_ENV_FILE = Join-Path $Backend "build\no.env"
    & $Py -m PyInstaller --noconfirm --clean --distpath (Join-Path $Backend "dist") --workpath (Join-Path $Backend "build") jeju_backend.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller 실패" }
} finally {
    Remove-Item Env:JEJU_ENV_FILE -ErrorAction SilentlyContinue
    Pop-Location
}
$Exe = Join-Path $Backend "dist\jeju-backend\jeju-backend.exe"
if (-not (Test-Path $Exe)) { throw "결과 파일이 없습니다: $Exe" }
Write-Host "완료: $Exe"
