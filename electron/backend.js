// 설치형 앱의 로컬 백엔드(사이드카) 관리: 포트 고르기 · 실행 · 준비 확인 · 종료 · 로그.
// 구성 (scripts/release.py 가 만든다)
//   resources/runtime/   이식형 파이썬 + 패키지 (python/, site-packages/, runtime.json). 바뀔 때만 새 설치 파일
//   resources/bundle/    앱 묶음: backend/ 소스 · frontend/out · core/<plat>/jeju-core · bundle.json. 바로 업데이트 대상
//   resources/data/      공개데이터 묶음 (data.json). 바뀌면 따로 받는다
// 실제로 돌리는 묶음은 사용자 폴더(userData/bundles/<버전>)에 두고(updater.js), backend/data 는 자료 폴더를 가리키는 링크로 잇는다.
// 카카오 지도 JS SDK 는 등록한 도메인에서만 동작하므로 포트를 무작위로 고르지 않는다:
//   기본 23453 (JEJU_PORT 또는 app-config.json 의 port), 쓰는 중이면 23454 … 23460 순서로. 창 주소는 항상 http://127.0.0.1:<포트>
const { spawn, execFile } = require('child_process');
const fs = require('fs');
const http = require('http');
const net = require('net');
const path = require('path');

const HOST = '127.0.0.1';
const DEFAULT_PORT = 23453;
const PORT_SPAN = 8;
const PLAT = `${process.platform === 'win32' ? 'win' : process.platform === 'darwin' ? 'mac' : 'linux'}-${process.arch}`;
// 백엔드로 넘길 환경변수 (app-config.json 의 env · 이 앱을 띄운 환경변수에서)
const PASS_ENV = [
  'JEJU_LLM_MODE', 'JEJU_LLM_BASE_URL', 'JEJU_LLM_KEY', 'GEMINI_API_KEY',
  'JEJU_IMAGE_BASE_URL', 'JEJU_IMAGE_API_KEY', 'JEJU_IMAGE_MODEL', 'JEJU_IMAGE_SIZE', 'JEJU_IMAGE_RESPONSE_FORMAT', 'JEJU_IMAGE_TIMEOUT',
  'JEJU_TTS_BASE_URL', 'JEJU_TTS_API_KEY', 'JEJU_TTS_MODEL', 'JEJU_TTS_TIMEOUT',
  'KAKAO_JS_KEY', 'KAKAO_REST_API_KEY', 'JEJU_CENTER_DIR',
  'KMA_ASOS_SERVICE_KEY', 'KMA_J_SERVICE_KEY', 'DATA_GO_KR_SERVICE_KEY', 'NAVER_CLIENT_ID_KEY', 'JEJU_CLIENT_SECRET_KEY',
];

function readJson(file) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')); } catch (_) { return {}; }
}

// 설정: 설치 파일에 든 resources/app-config.json → 사용자 폴더 userData/app-config.json 이 덮어씀
function loadConfig(resourcesDir, userDir) {
  const base = readJson(path.join(resourcesDir, 'app-config.json'));
  const user = readJson(path.join(userDir, 'app-config.json'));
  return { ...base, ...user, env: { ...(base.env || {}), ...(user.env || {}) } };
}

function portFree(port) {
  return new Promise((resolve) => {
    const srv = net.createServer();
    srv.once('error', () => resolve(false));
    srv.once('listening', () => srv.close(() => resolve(true)));
    srv.listen(port, HOST);
  });
}

async function pickPort(preferred) {
  const start = Number(preferred) || DEFAULT_PORT;
  for (let p = start; p < start + PORT_SPAN; p += 1) {
    if (await portFree(p)) return p;
  }
  throw new Error(`포트 ${start}~${start + PORT_SPAN - 1} 이 모두 사용 중입니다. 다른 프로그램을 닫고 다시 실행하세요.`);
}

function pythonExe(runtimeDir) {
  // 링크(python3 → python3.11)는 설치 파일 포장 때 깨질 수 있어 실제 파일을 부른다
  return process.platform === 'win32' ? path.join(runtimeDir, 'python', 'python.exe') : path.join(runtimeDir, 'python', 'bin', 'python3.11');
}

// 이 설치본에 이식형 파이썬과 묶음이 들어 있는지 (없으면 main.js 가 개발 서버 화면을 띄운다)
function packaged(resourcesDir) {
  return fs.existsSync(pythonExe(path.join(resourcesDir, 'runtime'))) && fs.existsSync(path.join(resourcesDir, 'bundle', 'bundle.json'));
}

// backend/data → 자료 폴더 (Windows 는 관리자 권한이 필요 없는 junction)
function linkData(bundleDir, dataDir) {
  const link = path.join(bundleDir, 'backend', 'data');
  try {
    const st = fs.lstatSync(link);
    if (st.isSymbolicLink() && path.resolve(fs.readlinkSync(link)).toLowerCase() === path.resolve(dataDir).toLowerCase()) return;
    if (st.isSymbolicLink() || process.platform === 'win32') {
      try { fs.unlinkSync(link); } catch (_) { fs.rmdirSync(link); }
    } else {
      fs.rmSync(link, { recursive: true, force: true });
    }
  } catch (_) { /* 없음 */ }
  fs.symlinkSync(dataDir, link, process.platform === 'win32' ? 'junction' : 'dir');
}

function health(port) {
  return new Promise((resolve) => {
    const req = http.get({ host: HOST, port, path: '/api/health', timeout: 1500 }, (res) => {
      res.resume();
      resolve(res.statusCode === 200);
    });
    req.on('error', () => resolve(false));
    req.on('timeout', () => { req.destroy(); resolve(false); });
  });
}

async function waitReady(port, child, timeoutMs) {
  const until = Date.now() + timeoutMs;
  while (Date.now() < until) {
    if (child.exitCode !== null) throw new Error(`백엔드가 시작하자마자 종료됐습니다 (코드 ${child.exitCode}).`);
    if (await health(port)) return;
    await new Promise((r) => setTimeout(r, 400));
  }
  throw new Error('백엔드가 제한 시간 안에 준비되지 않았습니다.');
}

// 백엔드 실행. bundleDir · dataDir 은 updater.active() 가 고른다. 돌려주는 값: { port, url, child, logFile }
async function start({ resourcesDir, userDir, bundleDir, dataDir, port: fixedPort }) {
  const cfg = loadConfig(resourcesDir, userDir);
  const port = fixedPort || await pickPort(process.env.JEJU_PORT || cfg.port);
  const runtimeDir = path.join(resourcesDir, 'runtime');
  const workspace = path.join(userDir, 'workspace');
  const logDir = path.join(userDir, 'logs');
  fs.mkdirSync(workspace, { recursive: true });
  fs.mkdirSync(logDir, { recursive: true });
  const logFile = path.join(logDir, 'backend.log');
  const log = fs.createWriteStream(logFile, { flags: 'w' });
  linkData(bundleDir, dataDir);

  // 우선순위: 앱을 띄운 환경변수 > userData/app-config.json > 설치 파일의 app-config.json
  const fromCfg = Object.fromEntries(Object.entries(cfg.env)
    .filter(([k, v]) => v !== '' && v != null && (PASS_ENV.includes(k) || k.startsWith('JEJU_')))
    .map(([k, v]) => [k, String(v)]));
  const env = { ...fromCfg, ...process.env };
  for (const k of Object.keys(env)) if (k.startsWith('PYTHON')) delete env[k];   // 사용자 PC 의 파이썬 설정이 섞이지 않게
  const core = path.join(bundleDir, 'core', PLAT, process.platform === 'win32' ? 'jeju-core.exe' : 'jeju-core');
  Object.assign(env, {
    PYTHONPATH: [path.join(bundleDir, 'backend'), path.join(runtimeDir, 'site-packages')].join(path.delimiter),
    PYTHONNOUSERSITE: '1',
    PYTHONUTF8: '1',
    PYTHONIOENCODING: 'utf-8',
    // PYTHONPYCACHEPREFIX 는 지정하지 않는다: 설치 때 미리 컴파일해 둔 .pyc(__pycache__) 를 그대로 써야 첫 실행이 빠르다
    JEJU_DESKTOP: '1',
    JEJU_WORKSPACE: workspace,
    JEJU_USER_DATA: userDir,
    JEJU_ENV_FILE: path.join(userDir, '.env'),
    JEJU_DB_ENGINE: 'sqlite',
    JEJU_SQLITE_PATH: path.join(workspace, 'jeju_agent.sqlite3'),
    JEJU_WEB_DIR: path.join(bundleDir, 'frontend', 'out'),
    ...(fs.existsSync(core) ? { JEJU_CORE_BIN: core } : {}),
  });

  const py = pythonExe(runtimeDir);
  if (!fs.existsSync(py)) throw new Error(`파이썬 실행 파일이 없습니다: ${py}`);
  // --exit-with-stdin: 이 앱이 비정상 종료돼도 파이프가 닫히면 백엔드가 스스로 끝난다 (포트를 붙잡고 남지 않게)
  const child = spawn(py, [path.join(bundleDir, 'backend', 'server_entry.py'), '--host', HOST, '--port', String(port),
    '--workspace', workspace, '--exit-with-stdin'], { cwd: workspace, env, windowsHide: true, stdio: ['pipe', 'pipe', 'pipe'] });
  child.stdout.pipe(log);
  child.stderr.pipe(log);
  await waitReady(port, child, Number(cfg.startup_timeout_sec || 420) * 1000);
  return { port, url: `http://${HOST}:${port}`, child, logFile };
}

// 종료: Windows 는 자식 프로세스까지 함께 끝낸다. 끝날 때까지 기다릴 수 있게 Promise
function stop(child) {
  return new Promise((resolve) => {
    if (!child || child.exitCode !== null) { resolve(); return; }
    child.once('exit', () => resolve());
    if (process.platform === 'win32') {
      execFile('taskkill', ['/pid', String(child.pid), '/T', '/F'], () => {});
    } else {
      child.kill('SIGTERM');
      setTimeout(() => { if (child.exitCode === null) child.kill('SIGKILL'); }, 3000).unref();
    }
    setTimeout(resolve, 6000).unref();
  });
}

module.exports = { start, stop, packaged, loadConfig, HOST, DEFAULT_PORT, PLAT };
