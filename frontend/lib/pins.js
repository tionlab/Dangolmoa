// 앱스 즐겨찾기 (핀) — 원본은 서버 가게 자료(pins), 브라우저에는 화면을 빨리 그리기 위한 사본. 에이전트 · MCP 도 store_data(pins)로 바꿀 수 있다.
// 바뀌면 'jeju-pins' 이벤트로 사이드바 · 앱스가 함께 다시 그린다.
import { fetchPageData, savePageData } from './api';
import { storeId } from './store';

const KEY = 'jeju-agent-pins-v1';

const local = () => { try { const v = JSON.parse(localStorage.getItem(KEY) || '[]'); return Array.isArray(v) ? v : []; } catch (_) { return []; } };
const put = (list) => {
  try { localStorage.setItem(KEY, JSON.stringify(list)); } catch (_) { /* quota */ }
  window.dispatchEvent(new CustomEvent('jeju-pins', { detail: list }));
};

export const loadPins = local;

// 서버 값으로 맞춘다 (처음 열 때 · 에이전트가 바꿨을 때). 서버에 아직 없으면 브라우저 사본을 올린다.
export async function syncPins() {
  const sid = storeId();
  if (!sid) return;
  try {
    const r = await fetchPageData(sid, 'pins');
    if (Array.isArray(r.value)) put(r.value);
    else if (local().length) await savePageData(sid, 'pins', local());
  } catch (_) { /* 연결이 끊겨도 사본으로 */ }
}

export function togglePin(item) {
  const cur = local();
  const next = cur.some((p) => p.id === item.id) ? cur.filter((p) => p.id !== item.id) : [...cur, { id: item.id, open: item.open, title: item.title }];
  put(next);
  const sid = storeId();
  if (sid) savePageData(sid, 'pins', next).catch(() => {});
  return next;
}
