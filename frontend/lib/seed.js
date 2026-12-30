// 시연용 가상 가게(사업자번호 000-00-00000 등)의 예시 자료를 가게 자료에 채운다 — 이미 자료가 있는 칸은 건드리지 않는다.
import { fetchPageData, savePageData } from './api';
import { storeId } from './store';

export async function applySeed(seed) {
  const sid = storeId();
  if (!sid || !seed || typeof seed !== 'object') return;
  const done = [];
  for (const [key, value] of Object.entries(seed)) {
    try {
      const cur = (await fetchPageData(sid, key)).value;
      if (Array.isArray(cur) && cur.length) continue;
      await savePageData(sid, key, value);
      done.push(key);
    } catch (_) { /* 한 칸 실패해도 나머지는 채운다 */ }
  }
  if (done.length) window.dispatchEvent(new CustomEvent('jeju-store-changed', { detail: done }));
}

// 둘러보기 종료: 시연용으로 채운 예시 자료(id 가 demo 로 시작)만 지운다. 사장님이 직접 넣은 것은 남는다.
const SEED_KEYS = ['calendar', 'inventory', 'customers', 'orders', 'bookings', 'reservations', 'appointments'];
export async function removeSeed() {
  const sid = storeId();
  if (!sid) return;
  for (const key of SEED_KEYS) {
    try {
      const cur = (await fetchPageData(sid, key)).value;
      if (Array.isArray(cur) && cur.some((x) => String(x.id || '').startsWith('demo'))) await savePageData(sid, key, cur.filter((x) => !String(x.id || '').startsWith('demo')));
    } catch (_) { /* 다음 칸 */ }
  }
  window.dispatchEvent(new CustomEvent('jeju-store-changed', { detail: SEED_KEYS }));
}

// 둘러보기 시작: 시연용 가상 가게(000-00-00000)를 불러와 가게 정보와 예시 자료를 채운다
export async function startDemo(fetchJSON) {
  const r = await fetchJSON('/api/biz/lookup?brn=0000000000');
  if (!r.ok || !r.found) throw new Error('둘러보기 자료를 불러오지 못했어요.');
  await applySeed(r.seed);
  return { ...r.profile, brn: r.brn, demo: true };
}
