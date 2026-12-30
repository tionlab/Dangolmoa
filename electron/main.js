// 데스크톱 앱 본체 (단골모아(JEJU)).
//   설치형: resources/runtime 의 이식형 파이썬으로 앱 묶음의 백엔드를 PC 안에서 띄우고 http://127.0.0.1:<포트> 를 연다.
//     분석 파이프라인은 모두 PC 안에서 돈다. 바깥으로 나가는 것은 LLM · 사진 생성 · 음성 호출뿐 (app-config.json).
//   바로 업데이트: updater.js 가 앱 묶음 · 자료 묶음을 받아 두고, 적용하면 백엔드만 다시 띄운다 (재설치 없음).
//   개발: JEJU_AGENT_URL 이 있거나 설치본에 런타임이 없으면 그 주소(기본 http://127.0.0.1:23453)를 그대로 띄운다.
const { app, BrowserWindow, dialog, ipcMain, session, shell } = require('electron');
const path = require('path');
const backend = require('./backend');
const { Updater } = require('./updater');

const DEV_URL = process.env.JEJU_AGENT_URL || 'http://127.0.0.1:23453';
let win = null;
let sidecar = null;
let updater = null;

function resourcesDir() {
  // 설치형: process.resourcesPath · 포장 전 점검(npm start): scripts/release.py 가 같은 배치로 만든 electron/resources
  return app.isPackaged ? process.resourcesPath : path.join(__dirname, 'resources');
}

function createWindow() {
  win = new BrowserWindow({
    width: 1280,
    height: 860,
    minWidth: 960,
    minHeight: 640,
    title: '단골모아(JEJU)',
    icon: path.join(__dirname, 'build', 'icon.png'),        // 창 · 작업 표시줄 아이콘 (마스코트)
    backgroundColor: '#f4f7f6',
    // spellcheck 끔: 켜 두면 맞춤법 사전을 구글 서버에서 받는다 (PC 밖으로 나가는 연결을 줄인다)
    webPreferences: { contextIsolation: true, spellcheck: false, preload: path.join(__dirname, 'preload.js') },
  });
  win.setMenuBarVisibility(false);
  // 새 창으로 여는 링크(카드뉴스 · 리포트 · 외부 사이트 · 내려받기 페이지)는 기본 브라우저로
  win.webContents.setWindowOpenHandler(({ url }) => { shell.openExternal(url); return { action: 'deny' }; });
  win.on('closed', () => { win = null; });
  return win;
}

function splash(query) {
  if (win) win.loadFile(path.join(__dirname, 'splash.html'), query ? { query } : undefined);
}

function watchExit(sc) {
  sc.child.on('exit', (code) => {
    if (!app.isQuitting && !sc.replaced && win) {
      dialog.showErrorBox('백엔드 종료', `로컬 백엔드가 종료됐습니다 (코드 ${code}).\n로그: ${sc.logFile}\n앱을 다시 실행하세요.`);
    }
  });
}

async function launch(port) {
  const { bundleDir, dataDir } = updater.active();
  sidecar = await backend.start({ resourcesDir: resourcesDir(), userDir: app.getPath('userData'), bundleDir, dataDir, port });
  watchExit(sidecar);
  return sidecar;
}

// 받아 둔 새 판으로 바꾸기: 백엔드를 같은 포트로 다시 띄우고 창을 새로 고친다. 안 뜨면 이전 판으로 되돌린다
async function applyUpdate() {
  const next = updater.st.pending?.bundle?.version;
  const prev = updater.promote();
  if (!prev) return;
  const port = sidecar?.port;
  if (sidecar) { sidecar.replaced = true; await backend.stop(sidecar.child); }
  splash();
  try {
    await launch(port);
  } catch (e) {
    updater.rollback(prev, next);
    await launch(port);
  }
  updater.cleanup();
  if (win) win.loadURL(sidecar.url);
}

function wireIpc() {
  ipcMain.handle('update:status', () => updater.status());
  ipcMain.handle('update:check', () => updater.check());
  ipcMain.handle('update:auto', (_e, on) => updater.setAuto(on));
  ipcMain.handle('update:apply', () => applyUpdate());
  // 설정 › 「센터 자료 폴더 고르기」: Windows 폴더 선택 창
  ipcMain.handle('dialog:folder', async () => {
    const r = await dialog.showOpenDialog(win, { title: '센터 자료 폴더 고르기', properties: ['openDirectory'] });
    return r.canceled ? null : r.filePaths[0];
  });
  updater.on('change', (s) => { if (win) win.webContents.send('update:changed', s); });
}

// 맞춤법 검사 끄기: 창 설정만으로는 Chromium 이 사전(en-US)을 구글 서버에서 받아 온다 → 세션에서 끄고 받을 주소도 PC 안으로 막는다
function quietSession() {
  try {
    session.defaultSession.setSpellCheckerEnabled(false);
    session.defaultSession.setSpellCheckerDictionaryDownloadURL('http://127.0.0.1:9/');
  } catch (_) { /* macOS 는 시스템 맞춤법을 써서 해당 없음 */ }
}

async function boot() {
  quietSession();
  createWindow();
  if (process.env.JEJU_AGENT_URL || !backend.packaged(resourcesDir())) {
    win.loadURL(process.env.JEJU_AGENT_URL || DEV_URL);
    return;
  }
  splash();
  const cfg = backend.loadConfig(resourcesDir(), app.getPath('userData'));
  updater = new Updater({ resourcesDir: resourcesDir(), userDir: app.getPath('userData'), cfg, shell: require('./package.json').jejuShell });
  wireIpc();
  try {
    if (updater.st.pending) {                             // 「나중에」로 미뤄 둔 새 판은 이번 실행 때 적용
      const next = updater.st.pending.bundle.version;
      const prev = updater.promote();
      try { await launch(); } catch (e) { updater.rollback(prev, next); await launch(); }
    } else {
      await launch();
    }
    updater.cleanup();
    if (win) win.loadURL(sidecar.url);
    updater.start();
  } catch (e) {
    splash({ error: String(e.message || e), log: path.join(app.getPath('userData'), 'logs', 'backend.log') });
  }
}

// 사용자 폴더를 영문 이름으로 고정 (제품 이름이 한글이라 기본값은 %APPDATA%\단골모아(JEJU) 가 된다)
app.setPath('userData', path.join(app.getPath('appData'), 'jeju-store-agent'));

// 한 번만 실행 (두 번째 실행은 기존 창을 앞으로)
if (!app.requestSingleInstanceLock()) {
  app.quit();
} else {
  app.on('second-instance', () => {
    if (win) { if (win.isMinimized()) win.restore(); win.focus(); }
  });
  app.whenReady().then(boot);
  // 끌 때: 설정 › 퇴실 정리가 켜져 있으면 결과 · 대화 · 가게 정보(백엔드)와 화면 저장소(localStorage 등)를 지운 뒤 백엔드를 끈다
  app.on('before-quit', (e) => {
    if (app.isQuitting) return;
    e.preventDefault();
    app.isQuitting = true;
    (async () => {
      try {
        if (sidecar) {
          const p = await fetch(`${sidecar.url}/api/settings/privacy`, { signal: AbortSignal.timeout(3000) }).then((r) => r.json());
          if (p.purge_on_exit) {
            await fetch(`${sidecar.url}/api/settings/purge`, { method: 'POST', signal: AbortSignal.timeout(8000) });
            await session.defaultSession.clearStorageData();
          }
        }
      } catch (_) { /* 정리에 실패해도 종료는 한다 (다음 실행 때 백엔드가 한 번 더 지움) */ }
      await backend.stop(sidecar && sidecar.child);
      app.quit();
    })();
  });
  app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
      win.loadURL(sidecar ? sidecar.url : (process.env.JEJU_AGENT_URL || DEV_URL));
    }
  });
}
