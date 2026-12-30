# 설치 파일 한 번에 만들기 (Windows 빌드 PC) → electron\dist\jeju-store-agent-setup-<버전>.exe
#   powershell -ExecutionPolicy Bypass -File scripts\build_electron.ps1          (LLM · 이미지 · 음성 주소는 환경변수로 넘긴다. 비우면 사용자가 앱 설정에서 키를 넣는다)
# 순서: ① 화면(Next.js 정적 빌드) ② 백엔드(PyInstaller) ③ resources 모으기 + app-config.json ④ electron-builder
# 값은 인자로 주거나 같은 이름의 환경변수(JEJU_LLM_BASE_URL · JEJU_IMAGE_BASE_URL · JEJU_IMAGE_MODEL · KAKAO_JS_KEY · KAKAO_REST_API_KEY)로 준다.
param(
    [string]$LlmBaseUrl = $(if ($env:JEJU_LLM_BASE_URL) { $env:JEJU_LLM_BASE_URL } else { "" }),
    [string]$ImageBaseUrl = $(if ($env:JEJU_IMAGE_BASE_URL) { $env:JEJU_IMAGE_BASE_URL } else { "" }),
    [string]$ImageModel = $(if ($env:JEJU_IMAGE_MODEL) { $env:JEJU_IMAGE_MODEL } else { "krea-2-turbo" }),
    [string]$KakaoJsKey = $env:KAKAO_JS_KEY,
    [string]$KakaoRestKey = $env:KAKAO_REST_API_KEY,
    [int]$Port = 23453,
    [switch]$SkipFrontend,
    [switch]$SkipBackend
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Electron = Join-Path $Root "electron"
$Res = Join-Path $Electron "resources"

if (-not $LlmBaseUrl) { Write-Warning "LlmBaseUrl 이 비어 있습니다. 심사용 엔드포인트 주소 없이 만들면 채팅이 동작하지 않습니다." }

# ① 화면
if (-not $SkipFrontend) {
    Push-Location (Join-Path $Root "frontend")
    try {
        $env:NEXT_TELEMETRY_DISABLED = "1"
        if (Test-Path "package-lock.json") { npm ci --no-audit --no-fund } else { npm install --no-audit --no-fund }
        if ($LASTEXITCODE -ne 0) { throw "npm 설치 실패 (frontend)" }
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "화면 빌드 실패" }
    } finally { Pop-Location }
}

# ② 백엔드
if (-not $SkipBackend) { & (Join-Path $PSScriptRoot "build_backend.ps1") }

# ③ resources 모으기 (설치 파일 안 resources\ 와 같은 배치)
if (Test-Path $Res) { Remove-Item $Res -Recurse -Force }
New-Item -ItemType Directory -Force -Path (Join-Path $Res "frontend") | Out-Null
Copy-Item (Join-Path $Root "backend\dist\jeju-backend") (Join-Path $Res "backend") -Recurse
Copy-Item (Join-Path $Root "frontend\out") (Join-Path $Res "frontend\out") -Recurse
$cfg = Get-Content (Join-Path $Electron "app-config.json") -Raw -Encoding UTF8 | ConvertFrom-Json
$cfg.port = $Port
$cfg.env.JEJU_LLM_MODE = "endpoint"
$cfg.env.JEJU_LLM_BASE_URL = "$LlmBaseUrl"
$cfg.env.JEJU_IMAGE_BASE_URL = "$ImageBaseUrl"
$cfg.env.JEJU_IMAGE_MODEL = "$ImageModel"
$cfg.env.KAKAO_JS_KEY = "$KakaoJsKey"
$cfg.env.KAKAO_REST_API_KEY = "$KakaoRestKey"
$json = $cfg | ConvertTo-Json -Depth 5
[System.IO.File]::WriteAllText((Join-Path $Res "app-config.json"), $json, (New-Object System.Text.UTF8Encoding($false)))

# ④ 설치 파일
Push-Location $Electron
try {
    if (Test-Path "package-lock.json") { npm ci --no-audit --no-fund } else { npm install --no-audit --no-fund }
    if ($LASTEXITCODE -ne 0) { throw "npm 설치 실패 (electron)" }
    npx electron-builder --win nsis --x64
    if ($LASTEXITCODE -ne 0) { throw "electron-builder 실패" }
} finally { Pop-Location }
Get-ChildItem (Join-Path $Electron "dist") -Filter "*.exe" | ForEach-Object { Write-Host ("완료: " + $_.FullName + "  (" + [math]::Round($_.Length / 1MB) + " MB)") }
