// 바로 업데이트 (재설치 없음): 배포 서버의 latest.json 을 30분마다(설정에서 끄고 켬) 확인하고,
// 새 앱 묶음(화면 · 백엔드 소스 · Rust 실행 파일)과 바뀐 자료 묶음만 받아 사용자 폴더에 풀어 둔다.
// 적용 = 백엔드를 새 묶음으로 다시 띄우고 창을 새로 고침. 나중에를 고르면 다음 실행 때 적용된다.
// 이식형 파이썬(runtime_version)이나 앱 껍데기(shell)가 바뀐 판은 새 설치 파일이 필요하다 → state 'installer'.
//   userData/update.json        { auto, bundle:{version,dir}, data:{version,dir,base}, pending, bad:[] }
//   userData/bundles/<버전>/     풀어 둔 앱 묶음 (지금 것 + 바로 전 것만 남김)
//   userData/data/<자료 버전>/   새로 받은 자료 (설치 파일의 resources/data 보다 새것일 때만)
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');
const { EventEmitter } = require('events');

const EVERY_MS = 30 * 60 * 1000;
const FIRST_CHECK_MS = 20 * 1000;
const DEFAULT_URL = '';   // 배포 사이트 주소 (app-config.json 의 update_url). 비우면 업데이트를 확인하지 않는다

const readJson = (f) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch (_) { return null; } };
const writeJson = (f, v) => { fs.mkdirSync(path.dirname(f), { recursive: true }); fs.writeFileSync(`${f}.tmp`, JSON.stringify(v, null, 1)); fs.renameSync(`${f}.tmp`, f); };
const newer = (a, b) => {                                 // a 가 b 보다 새 버전인가 (1.0.12 > 1.0.9)
  const pa = String(a || '0').split('.').map(Number); const pb = String(b || '0').split('.').map(Number);
  for (let i = 0; i < Math.max(pa.length, pb.length); i += 1) { if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) > (pb[i] || 0); }
  return false;
};

class Updater extends EventEmitter {
  constructor({ resourcesDir, userDir, cfg, shell }) {
    super();
    this.res = resourcesDir;
    this.user = userDir;
    this.base = String(cfg.update_url || DEFAULT_URL).replace(/\/+$/, '');
    this.shell = shell;                                     // 이 설치본의 껍데기 지문 (package.json jejuShell)
    this.file = path.join(userDir, 'update.json');
    this.st = { auto: true, bad: [], ...(readJson(this.file) || {}) };
    this.live = { state: 'idle' };
    this.timer = null;
    this.busy = false;
  }

  save() { writeJson(this.file, this.st); }

  runtime() { return readJson(path.join(this.res, 'runtime', 'runtime.json')) || {}; }

  // 지금 쓸 묶음 · 자료. 설치 파일의 묶음이 더 새것이면(새로 설치함) 그것을 사용자 폴더로 복사해 쓴다
  active() {
    const shipped = readJson(path.join(this.res, 'bundle', 'bundle.json')) || {};
    let b = this.st.bundle;
    const ok = b && readJson(path.join(b.dir, 'bundle.json')) && (readJson(path.join(b.dir, 'bundle.json')).runtime_version === this.runtime().runtime_version);
    if (!ok || newer(shipped.version, b.version)) {
      const dir = path.join(this.user, 'bundles', shipped.version);
      if (!fs.existsSync(path.join(dir, 'bundle.json'))) {
        fs.rmSync(dir, { recursive: true, force: true });
        fs.cpSync(path.join(this.res, 'bundle'), dir, { recursive: true });
      }
      b = { version: shipped.version, dir };
      this.st.bundle = b;
    }
    const shippedData = readJson(path.join(this.res, 'data', 'data.json')) || {};
    let d = this.st.data;
    if (!d || d.base !== shippedData.version || !fs.existsSync(d.dir)) d = { version: shippedData.version, dir: path.join(this.res, 'data'), base: shippedData.version };
    this.st.data = d;
    this.save();
    return { bundleDir: b.dir, dataDir: d.dir, version: b.version };
  }

  status() {
    const cur = readJson(path.join(this.st.bundle?.dir || path.join(this.res, 'bundle'), 'bundle.json')) || {};
    return { auto: this.st.auto !== false, ...this.live, current: { version: cur.version, date: cur.date },
             lastCheck: this.st.lastCheck, downloadPage: this.base.replace(/\/releases$/, '/download') };
  }

  set(live) { this.live = { ...this.live, ...live }; this.emit('change', this.status()); }

  start() {
    clearInterval(this.timer);
    this.timer = null;
    if (this.st.auto === false || !this.base) return;
    setTimeout(() => this.check().catch(() => {}), FIRST_CHECK_MS).unref();
    this.timer = setInterval(() => this.check().catch(() => {}), EVERY_MS);
  }

  setAuto(on) { this.st.auto = Boolean(on); this.save(); this.start(); this.emit('change', this.status()); return this.status(); }

  async download(rel, want, dest) {
    const res = await fetch(`${this.base}/${rel.url}`, { signal: AbortSignal.timeout(30 * 60 * 1000) });
    if (!res.ok) throw new Error(`내려받기 실패 (${res.status})`);
    const tmp = `${dest}.part`;
    const out = fs.createWriteStream(tmp);
    const hash = crypto.createHash('sha256');
    let got = 0;
    for await (const chunk of res.body) {
      hash.update(chunk);
      got += chunk.length;
      if (!out.write(chunk)) await new Promise((r) => out.once('drain', r));
      this.set({ progress: rel.size ? Math.min(1, (want.done + got) / want.total) : undefined });
    }
    await new Promise((r) => out.end(r));
    if (hash.digest('hex') !== rel.sha256) { fs.rmSync(tmp, { force: true }); throw new Error('받은 파일이 손상됐습니다'); }
    fs.renameSync(tmp, dest);
    want.done += got;
  }

  async unpack(file, dir) {
    const tar = require('tar');
    const tmp = `${dir}.part`;
    fs.rmSync(tmp, { recursive: true, force: true });
    fs.mkdirSync(tmp, { recursive: true });
    await tar.x({ file, cwd: tmp });
    fs.rmSync(dir, { recursive: true, force: true });
    fs.renameSync(tmp, dir);
    fs.rmSync(file, { force: true });
  }

  async check() {
    if (this.busy || !this.base) return this.status();
    this.busy = true;
    this.set({ state: 'checking', message: undefined, progress: undefined });
    try {
      const res = await fetch(`${this.base}/latest.json?t=${Date.now()}`, { signal: AbortSignal.timeout(15000) });
      if (!res.ok) throw new Error(`배포 서버 응답 ${res.status}`);
      const L = await res.json();
      this.st.lastCheck = new Date().toISOString();
      const cur = this.active();
      const latest = { version: L.version, date: L.date, notes: L.notes };
      if (!newer(L.version, cur.version) || (this.st.bad || []).includes(L.version)) { this.set({ state: 'latest', latest }); return this.status(); }
      if (L.runtime_version !== this.runtime().runtime_version || (L.shell && this.shell && L.shell !== this.shell)) {
        this.set({ state: 'installer', latest }); return this.status();
      }
      const bundleDir = path.join(this.user, 'bundles', L.version);
      const needData = L.data && L.data.version !== this.st.data?.version;
      const dataDir = needData ? path.join(this.user, 'data', L.data.version) : null;
      const want = { done: 0, total: (L.bundle.size || 0) + (needData ? L.data.size || 0 : 0) || 1 };
      this.set({ state: 'downloading', latest, progress: 0 });
      fs.mkdirSync(path.join(this.user, 'update'), { recursive: true });
      if (!fs.existsSync(path.join(bundleDir, 'bundle.json'))) {
        const f = path.join(this.user, 'update', `bundle-${L.version}.tar.gz`);
        await this.download(L.bundle, want, f);
        await this.unpack(f, bundleDir);
      }
      if (needData && !fs.existsSync(path.join(dataDir, 'data.json'))) {
        const f = path.join(this.user, 'update', `data-${L.data.version}.tar.gz`);
        await this.download(L.data, want, f);
        await this.unpack(f, dataDir);
      }
      this.st.pending = { bundle: { version: L.version, dir: bundleDir },
                          data: needData ? { version: L.data.version, dir: dataDir, base: this.st.data?.base } : null };
      this.save();
      this.set({ state: 'ready', latest, progress: 1 });
    } catch (e) {
      this.set({ state: 'error', message: String(e.message || e) });
    } finally {
      this.busy = false;
    }
    return this.status();
  }

  // 받아 둔 새 판을 지금 것으로 바꾼다 (실제 재시작은 main.js 의 restart). 돌려주는 값: 바로 전 상태 (되돌리기용)
  promote() {
    const p = this.st.pending;
    if (!p) return null;
    const prev = { bundle: this.st.bundle, data: this.st.data };
    this.st.bundle = p.bundle;
    if (p.data) this.st.data = p.data;
    this.st.pending = null;
    this.save();
    this.set({ state: 'idle', progress: undefined });
    return prev;
  }

  // 새 판으로 백엔드가 안 뜨면: 바로 전 판으로 되돌리고 그 버전은 건너뛴다
  rollback(prev, badVersion) {
    if (prev) { this.st.bundle = prev.bundle; this.st.data = prev.data; }
    this.st.bad = [...new Set([...(this.st.bad || []), badVersion])].slice(-10);
    this.save();
    this.set({ state: 'error', message: `새 버전 ${badVersion} 을(를) 켜지 못해 이전 버전으로 돌아왔어요.` });
  }

  // 지금 것 + 바로 전 것만 남기고 지운다
  cleanup() {
    const keepB = new Set([this.st.bundle?.dir, this.st.pending?.bundle?.dir].filter(Boolean).map((d) => path.resolve(d)));
    const root = path.join(this.user, 'bundles');
    const dirs = fs.existsSync(root) ? fs.readdirSync(root).map((n) => path.join(root, n)) : [];
    dirs.sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs);
    let spare = 1;
    for (const d of dirs) {
      if (keepB.has(path.resolve(d))) continue;
      if (spare > 0) { spare -= 1; continue; }
      fs.rmSync(d, { recursive: true, force: true });
    }
    const droot = path.join(this.user, 'data');
    const keepD = new Set([this.st.data?.dir, this.st.pending?.data?.dir].filter(Boolean).map((d) => path.resolve(d)));
    for (const n of fs.existsSync(droot) ? fs.readdirSync(droot) : []) {
      if (!keepD.has(path.resolve(path.join(droot, n)))) fs.rmSync(path.join(droot, n), { recursive: true, force: true });
    }
  }
}

module.exports = { Updater, newer };
