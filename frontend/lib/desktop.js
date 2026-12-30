// 설치형 앱(Electron) 연결과 내려받기 페이지가 함께 쓰는 작은 도구들.
import { API_BASE } from './api';

export const bridge = () => (typeof window !== 'undefined' ? window.jejuDesktop : undefined);

// 「2026년 11월 18일」 (한국 시간 기준)
export function fmtDate(iso) {
  const d = new Date(iso);
  if (!iso || Number.isNaN(d.getTime())) return '';
  const p = new Intl.DateTimeFormat('ko-KR', { timeZone: 'Asia/Seoul', year: 'numeric', month: 'numeric', day: 'numeric' }).formatToParts(d);
  const g = (t) => p.find((x) => x.type === t)?.value;
  return `${g('year')}년 ${g('month')}월 ${g('day')}일`;
}

export function fmtSize(n) {
  if (!n) return '';
  return n >= 1e9 ? `${(n / 1e9).toFixed(1)}GB` : `${Math.max(1, Math.round(n / 1e6))}MB`;
}

// by: auto(자동 판별 · 나중에 자료가 생기면 다시 찾음) · user(사용자가 「센터 PC 아님」을 고름 · 찾지 않음)
export async function postCenterMode(mode, by = 'auto') {
  try {
    await fetch(`${API_BASE}/api/center/mode`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ mode, by }) });
  } catch (_) { /* 저장 못 해도 이번엔 그대로 진행 */ }
}

// 센터 PC 확인 → {found, count}. 실패하면 found:false
export async function scanCenter(signal) {
  try {
    const r = await fetch(`${API_BASE}/api/center/scan`, { signal });
    if (!r.ok) return { found: false, count: 0, error: true };
    const j = await r.json();
    return { found: Boolean(j.found), count: j.count || (j.kinds || []).length || 0, partial: j.partial || [] };
  } catch (e) {
    return { found: false, count: 0, error: true, aborted: e?.name === 'AbortError' };
  }
}

// /releases/latest.json → 객체, 없으면 null
export async function fetchLatest() {
  try {
    const r = await fetch(`${API_BASE}/releases/latest.json`, { cache: 'no-store' });
    if (!r.ok) return null;
    const j = await r.json();
    return j && j.version ? j : null;
  } catch (_) { return null; }
}

export function detectOS() {
  if (typeof navigator === 'undefined') return '';
  const ua = navigator.userAgent || '';
  if (/Android|iPhone|iPad|iPod/i.test(ua)) return 'mobile';
  if (/Windows/i.test(ua)) return /WOW64|Win64|x64|amd64/i.test(ua) ? 'win-x64' : 'win-ia32';   // 64비트 표시가 없으면 32비트 Windows
  if (/Mac/i.test(ua)) return 'mac';
  if (/Linux|X11/i.test(ua)) return 'linux';
  return '';
}

// 설정 › 「센터 자료 폴더 고르기」: 설치형 앱의 폴더 선택 창 → 그 폴더도 찾는다. 돌려주는 값: {found, count, partial} 또는 null(취소)
export async function pickCenterFolder() {
  const pick = bridge()?.pickFolder;
  if (!pick) return null;
  const path = await pick();
  if (!path) return null;
  try {
    const r = await fetch(`${API_BASE}/api/center/dir`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ path }) });
    return await r.json();
  } catch (_) {
    return { ok: false };
  }
}

export const PARTIAL_HINT = '센터 자료를 찾았지만 일부 칸만 들어 있어요. 조회 화면에서 칸을 고르지 말고(조건 없이) 다시 내려받아 주세요.';
